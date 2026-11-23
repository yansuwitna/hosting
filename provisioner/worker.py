#!/usr/bin/env python3
"""Small, allow-listed root helper for hosting account provisioning."""

import json
import grp
import hashlib
import os
import pwd
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys

SOCKET_PATH = os.environ.get("PROVISIONER_SOCKET", "/run/hosting-provisioner.sock")
HOSTING_ROOT = os.environ.get("HOSTING_ROOT", "/srv/hosting")
PUBLIC_ROOT = os.environ.get("HOSTING_PUBLIC_ROOT", "/home")
HOSTING_ENV_FILE = os.environ.get("HOSTING_ENV_FILE", "/root/app/.env")
ALLOWED_UID = int(os.environ.get("PROVISIONER_ALLOWED_UID", "-1"))
MAX_REQUEST = 16_384
USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{2,31}$")
SUBDOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$")
DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
RESERVED_USERS = {"root", "www-data", "nobody", "mysql", "postgres", "daemon", "bin", "sys", "sync"}
HOSTING_DOMAIN = os.environ.get("HOSTING_DOMAIN", "tkj-smkn1abang.my.id").lower()
PHP_FPM_VERSION = os.environ.get("PHP_FPM_VERSION", "8.3")


class ProvisioningError(Exception):
    pass


def hosting_root_domains():
    configured = os.environ.get("HOSTING_ROOT_DOMAINS")
    if configured is None:
        try:
            if os.path.islink(HOSTING_ENV_FILE):
                raise ProvisioningError("hosting environment file cannot be a symbolic link")
            with open(HOSTING_ENV_FILE, encoding="utf-8") as environment_file:
                for line in environment_file:
                    key, separator, value = line.partition("=")
                    if separator and key.strip() == "HOSTING_ROOT_DOMAINS":
                        configured = value.strip().strip("\"'")
                        break
        except FileNotFoundError:
            pass
        except OSError as error:
            raise ProvisioningError("hosting root domains could not be read from the application environment") from error
    if not configured:
        configured = HOSTING_DOMAIN
    return {
        domain.strip().lower()
        for domain in configured.split(",")
        if domain.strip()
    }


def run(args, *, input_text=None):
    result = subprocess.run(
        args,
        input=input_text,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=30,
        check=False,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
    )
    if result.returncode != 0:
        detail = result.stderr.strip()
        suffix = f": {detail[-1500:]}" if detail else ""
        raise ProvisioningError(f"system operation failed ({os.path.basename(args[0])}){suffix}")
    return result.stdout.strip()


def schedule_php_fpm_reload():
    unit_name = f"hosting-fpm-reload-{secrets.token_hex(6)}"
    run([
        "/usr/bin/systemd-run",
        "--quiet",
        "--collect",
        f"--unit={unit_name}",
        "--on-active=3s",
        "/usr/bin/systemctl",
        "reload",
        f"php{PHP_FPM_VERSION}-fpm",
    ])


def sql_string(value):
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def database_sql(statement):
    return run(
        ["/usr/bin/mariadb", "--protocol=socket", "--user=root", "--batch", "--skip-column-names"],
        input_text=statement,
    )


def hosting_home_path(username):
    return os.path.join(HOSTING_ROOT, username)


def os_home_path(username):
    return os.path.join(PUBLIC_ROOT, username)


def public_html_path(username):
    return os.path.join(os_home_path(username), "public_html")


def validate_home_root():
    if os.path.islink(PUBLIC_ROOT):
        raise ProvisioningError("hosting public root cannot be a symbolic link")
    try:
        info = os.stat(PUBLIC_ROOT)
    except OSError as error:
        raise ProvisioningError("hosting public root is not accessible") from error
    if not os.path.isdir(PUBLIC_ROOT) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ProvisioningError("hosting public root must be a root-owned directory not writable by other users")


def configure_file_manager_permissions(username, account):
    home = os_home_path(username)
    public_html = public_html_path(username)
    if os.path.islink(home) or os.path.islink(public_html):
        raise ProvisioningError("hosting home cannot contain symbolic links")
    if not os.path.isdir(home) or not os.path.isdir(public_html):
        raise ProvisioningError("hosting public directory has not been created")
    if os.stat(home).st_uid != account.pw_uid or os.stat(public_html).st_uid != account.pw_uid:
        raise ProvisioningError("hosting directories must be owned by the matching Linux user")

    web_gid = grp.getgrnam("www-data").gr_gid
    os.chown(home, account.pw_uid, web_gid)
    os.chmod(home, 0o710)
    os.chown(public_html, account.pw_uid, web_gid)
    os.chmod(public_html, 0o2750)
    run(["/usr/bin/setfacl", "-m", "u:hosting-panel:--x", home])
    run(["/usr/bin/setfacl", "-m", "u:hosting-panel:rwx,m::rwx", public_html])
    default_acl = f"u::rwx,u:hosting-panel:rwx,u:{username}:rwx,g::r-x,m::rwx,o::---"
    run(["/usr/bin/find", public_html, "-type", "d", "-exec", "/usr/bin/setfacl", "-d", "-m", default_acl, "{}", "+"])
    run(["/usr/bin/setfacl", "-R", "-m", "u:hosting-panel:rwX", public_html])


def write_config(path, content):
    temporary_path = path + ".new"
    descriptor = os.open(temporary_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary_path, path)
    except Exception:
        try:
            os.unlink(temporary_path)
        except FileNotFoundError:
            pass
        raise


def configure_site(username, subdomain, runtime):
    if not DOMAIN_RE.fullmatch(HOSTING_DOMAIN):
        raise ProvisioningError("hosting domain is not configured")
    if runtime not in {"static", "php"}:
        raise ProvisioningError("Node.js publishing is not available yet")

    domain = f"{subdomain}.{HOSTING_DOMAIN}"
    home = os_home_path(username)
    nginx_available = f"/etc/nginx/sites-available/hosting-{username}.conf"
    nginx_enabled = f"/etc/nginx/sites-enabled/hosting-{username}.conf"
    pool_file = f"/etc/php/{PHP_FPM_VERSION}/fpm/pool.d/hosting-{username}.conf"
    fpm_socket = f"/run/php/php{PHP_FPM_VERSION}-fpm-{username}.sock"
    created_paths = []

    if os.path.lexists(nginx_available) or os.path.lexists(nginx_enabled):
        raise ProvisioningError("website configuration already exists")
    if runtime == "php" and os.path.lexists(pool_file):
        raise ProvisioningError("PHP pool configuration already exists")

    if runtime == "php":
        pool = f"""[hosting_{username}]
user = {username}
group = {username}
listen = {fpm_socket}
listen.owner = {username}
listen.group = www-data
listen.mode = 0660
pm = ondemand
pm.max_children = 2
pm.process_idle_timeout = 10s
pm.max_requests = 500
clear_env = yes
security.limit_extensions = .php
php_admin_flag[display_errors] = off
php_admin_flag[log_errors] = on
php_admin_value[memory_limit] = 96M
php_admin_value[max_execution_time] = 60
php_admin_value[upload_max_filesize] = 16M
php_admin_value[post_max_size] = 20M
php_admin_value[error_log] = {home}/logs/php-error.log
php_admin_value[open_basedir] = {home}:/usr/share/php
php_admin_value[session.save_path] = {home}/tmp
php_admin_value[upload_tmp_dir] = {home}/tmp
php_admin_value[sys_temp_dir] = {home}/tmp
"""
    else:
        pool = None

    php_location = ""
    if runtime == "php":
        php_location = f"""
    location ~ \\.php$ {{
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY "";
        fastcgi_pass unix:{fpm_socket};
    }}
"""
    else:
        php_location = """
    location ~* \\.php(?:$|/) {
        return 404;
    }
"""
    try_files = "try_files $uri $uri/ /index.php?$query_string;" if runtime == "php" else "try_files $uri $uri/ =404;"
    vhost = f"""server {{
    listen 127.0.0.1:8000;
    server_name {domain};
    root {home}/public_html;
    index {"index.php index.html" if runtime == "php" else "index.html"};
    server_tokens off;

    location / {{
        {try_files}
    }}

    location ~ /\\.(?!well-known).* {{
        deny all;
    }}

    location ~* \\.(?:bak|conf|dist|env|ini|log|sh|sql|swp)$ {{
        deny all;
    }}
{php_location}}}
"""

    try:
        if pool is not None:
            write_config(pool_file, pool)
            created_paths.append(pool_file)
            run([f"/usr/sbin/php-fpm{PHP_FPM_VERSION}", "-t"])
        write_config(nginx_available, vhost)
        created_paths.append(nginx_available)
        os.symlink(nginx_available, nginx_enabled)
        created_paths.append(nginx_enabled)
        run(["/usr/sbin/nginx", "-t"])
        if pool is not None:
            schedule_php_fpm_reload()
        run(["/usr/bin/systemctl", "reload", "nginx"])
    except Exception:
        for path in reversed(created_paths):
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        try:
            run(["/usr/sbin/nginx", "-t"])
            run(["/usr/bin/systemctl", "reload", "nginx"])
        except Exception:
            pass
        if pool is not None:
            try:
                run([f"/usr/sbin/php-fpm{PHP_FPM_VERSION}", "-t"])
                schedule_php_fpm_reload()
            except Exception:
                pass
        raise


def validate_request(payload):
    if payload.get("action") != "create_account":
        raise ProvisioningError("unsupported operation")

    account_id = payload.get("account_id")
    if type(account_id) is not int or account_id < 1:
        raise ProvisioningError("invalid account id")

    username = payload.get("username")
    if not isinstance(username, str) or not USERNAME_RE.fullmatch(username) or username in RESERVED_USERS:
        raise ProvisioningError("invalid Linux username")

    subdomain = payload.get("subdomain")
    if not isinstance(subdomain, str) or not SUBDOMAIN_RE.fullmatch(subdomain):
        raise ProvisioningError("invalid subdomain")

    runtime = payload.get("runtime")
    if runtime not in {"static", "php"}:
        raise ProvisioningError("invalid runtime")

    return account_id, username, subdomain, runtime


def create_account(payload):
    account_id, username, subdomain, runtime = validate_request(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    try:
        pwd.getpwnam(username)
    except KeyError:
        pass
    else:
        raise ProvisioningError("Linux username already exists")

    os.makedirs(HOSTING_ROOT, mode=0o711, exist_ok=True)
    if os.path.islink(HOSTING_ROOT):
        raise ProvisioningError("hosting root cannot be a symbolic link")
    root_stat = os.stat(HOSTING_ROOT)
    if not os.path.isdir(HOSTING_ROOT) or root_stat.st_uid != 0 or root_stat.st_mode & 0o022:
        raise ProvisioningError("hosting root must be a root-owned directory not writable by other users")
    os.chown(HOSTING_ROOT, 0, 0)
    os.chmod(HOSTING_ROOT, 0o711)
    home = hosting_home_path(username)
    os_home = os_home_path(username)
    validate_home_root()
    if os.path.lexists(home) or os.path.lexists(os_home):
        raise ProvisioningError("account directory already exists")

    database_name = f"hosting_{account_id}"
    database_user = f"h{account_id}"
    database_password = secrets.token_urlsafe(32)
    database_created = False
    database_user_created = False
    site_configured = False
    user_created = False

    try:
        run(["/usr/sbin/useradd", "--no-create-home", "--home-dir", os_home, "--shell", "/usr/sbin/nologin", "--user-group", username])
        user_created = True
        account = pwd.getpwnam(username)
        os.mkdir(os_home, 0o750)
        web_gid = grp.getgrnam("www-data").gr_gid
        os.chown(os_home, account.pw_uid, web_gid)
        os.chmod(os_home, 0o710)
        os.mkdir(hosting_home_path(username), 0o700)
        os.chown(hosting_home_path(username), account.pw_uid, account.pw_gid)
        for folder, mode in (("public_html", 0o2750), ("app", 0o700), ("logs", 0o700), ("tmp", 0o700)):
            path = os.path.join(os_home, folder)
            os.mkdir(path, mode)
            os.chown(path, account.pw_uid, web_gid if folder == "public_html" else account.pw_gid)
            os.chmod(path, mode)
        configure_file_manager_permissions(username, account)

        db_account = f"{sql_string(database_user)}@'localhost'"
        database_sql(f"CREATE DATABASE `{database_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n")
        database_created = True
        database_sql(f"CREATE USER {db_account} IDENTIFIED BY {sql_string(database_password)};\n")
        database_user_created = True
        database_sql(f"GRANT ALL PRIVILEGES ON `{database_name}`.* TO {db_account};\n")
        configure_site(username, subdomain, runtime)
        site_configured = True

        return {
            "ok": True,
            "account_id": account_id,
            "username": username,
            "subdomain": subdomain,
            "runtime": runtime,
            "home": home,
            "hosting_root": hosting_home_path(username),
            "database_name": database_name,
            "database_username": database_user,
            "database_password": database_password,
            "status": "provisioned",
        }
    except Exception:
        if site_configured:
            try:
                nginx_available = f"/etc/nginx/sites-available/hosting-{username}.conf"
                nginx_enabled = f"/etc/nginx/sites-enabled/hosting-{username}.conf"
                pool_file = f"/etc/php/{PHP_FPM_VERSION}/fpm/pool.d/hosting-{username}.conf"
                for path in (nginx_enabled, nginx_available, pool_file):
                    try:
                        os.unlink(path)
                    except FileNotFoundError:
                        pass
                run(["/usr/sbin/nginx", "-t"])
                run(["/usr/bin/systemctl", "reload", "nginx"])
                if runtime == "php":
                    run([f"/usr/sbin/php-fpm{PHP_FPM_VERSION}", "-t"])
                    schedule_php_fpm_reload()
            except Exception:
                pass
        if database_created or database_user_created:
            try:
                if database_user_created:
                    database_sql(f"DROP USER IF EXISTS {sql_string(database_user)}@'localhost';\n")
                if database_created:
                    database_sql(f"DROP DATABASE IF EXISTS `{database_name}`;\n")
            except Exception:
                pass
        if user_created:
            try:
                run(["/usr/sbin/userdel", username])
            except Exception:
                pass
        if os.path.isdir(hosting_home_path(username)) and not os.path.islink(hosting_home_path(username)):
            shutil.rmtree(hosting_home_path(username), ignore_errors=True)
        if os.path.isdir(os_home) and not os.path.islink(os_home):
            shutil.rmtree(os_home, ignore_errors=True)
        raise


def validate_os_username(payload):
    username = payload.get("username")
    if not isinstance(username, str) or not USERNAME_RE.fullmatch(username) or username in RESERVED_USERS:
        raise ProvisioningError("invalid Linux username")
    return username


def validate_database_account(username, database_username, password):
    expected_username = "h" + hashlib.sha256(username.encode()).hexdigest()[:10]
    if not isinstance(database_username, str) or database_username != expected_username:
        raise ProvisioningError("database login does not belong to this hosting user")
    if (not isinstance(password, str) or len(password) < 12 or len(password) > 256
            or "\x00" in password):
        raise ProvisioningError("database login password is invalid")
    return database_username, password


def create_database_login(username, database_username, password):
    database_username, password = validate_database_account(username, database_username, password)
    quoted_user = sql_string(database_username)
    exists = database_sql(
        "SELECT COUNT(*) FROM mysql.user WHERE User=" + quoted_user + " AND Host='localhost';\n"
    )
    created = False
    try:
        if exists == "0":
            database_sql(f"CREATE USER {quoted_user}@'localhost' IDENTIFIED BY {sql_string(password)};\n")
            created = True
        else:
            database_sql(f"ALTER USER {quoted_user}@'localhost' IDENTIFIED BY {sql_string(password)};\n")
    except Exception:
        if created:
            try:
                database_sql(f"DROP USER IF EXISTS {quoted_user}@'localhost';\n")
            except Exception:
                pass
        raise


def create_hosting_user(payload):
    username = validate_os_username(payload)
    database_username, database_password = validate_database_account(
        username, payload.get("database_username"), payload.get("database_password")
    )
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    os_home = os_home_path(username)
    hosting_home = hosting_home_path(username)
    validate_home_root()
    try:
        existing_account = pwd.getpwnam(username)
    except KeyError:
        existing_account = None

    if existing_account is not None:
        try:
            private_group = grp.getgrnam(username)
        except KeyError as error:
            raise ProvisioningError("existing Linux account does not have its hosting group") from error
        if (existing_account.pw_dir != os_home or existing_account.pw_shell != "/usr/sbin/nologin"
                or existing_account.pw_gid != private_group.gr_gid):
            raise ProvisioningError("Linux username already belongs to a different system account")
        if os.path.islink(os_home) or not os.path.isdir(os_home) or os.stat(os_home).st_uid != existing_account.pw_uid:
            raise ProvisioningError("existing Linux home directory is missing or unsafe")
        if os.path.islink(hosting_home) or not os.path.isdir(hosting_home) or os.stat(hosting_home).st_uid != existing_account.pw_uid:
            raise ProvisioningError("existing hosting directory is missing or unsafe")
        legacy_public_html = os.path.join(hosting_home, "public_html")
        if os.path.isdir(legacy_public_html) and not os.path.lexists(public_html_path(username)):
            shutil.move(legacy_public_html, public_html_path(username))
        for folder in ("app", "logs", "tmp"):
            legacy_path = os.path.join(hosting_home, folder)
            home_path = os.path.join(os_home, folder)
            if os.path.isdir(legacy_path) and not os.path.lexists(home_path):
                shutil.move(legacy_path, home_path)
            elif not os.path.lexists(home_path):
                os.mkdir(home_path, 0o700)
                os.chown(home_path, existing_account.pw_uid, existing_account.pw_gid)
                os.chmod(home_path, 0o700)
        if not os.path.isdir(public_html_path(username)):
            os.mkdir(public_html_path(username), 0o2750)
            os.chown(public_html_path(username), existing_account.pw_uid, grp.getgrnam("www-data").gr_gid)
        configure_file_manager_permissions(username, existing_account)
        create_database_login(username, database_username, database_password)
        return {"ok": True, "username": username, "home": os_home, "hosting_root": hosting_home, "database_username": database_username, "status": "already-created"}

    os.makedirs(HOSTING_ROOT, mode=0o711, exist_ok=True)
    if os.path.islink(HOSTING_ROOT):
        raise ProvisioningError("hosting root cannot be a symbolic link")
    root_stat = os.stat(HOSTING_ROOT)
    if not os.path.isdir(HOSTING_ROOT) or root_stat.st_uid != 0 or root_stat.st_mode & 0o022:
        raise ProvisioningError("hosting root must be a root-owned directory not writable by other users")
    home = hosting_home
    if os.path.lexists(home) or os.path.lexists(os_home):
        raise ProvisioningError("account directory already exists")

    user_created = False
    try:
        run(["/usr/sbin/useradd", "--no-create-home", "--home-dir", os_home, "--shell", "/usr/sbin/nologin", "--user-group", username])
        user_created = True
        account = pwd.getpwnam(username)
        web_gid = grp.getgrnam("www-data").gr_gid
        os.mkdir(home, 0o700)
        os.chown(home, account.pw_uid, web_gid)
        os.chmod(home, 0o700)
        os.mkdir(os_home, 0o750)
        os.chown(os_home, account.pw_uid, web_gid)
        os.chmod(os_home, 0o710)
        for folder, mode in (("public_html", 0o2750), ("app", 0o700), ("logs", 0o700), ("tmp", 0o700)):
            path = os.path.join(os_home, folder)
            os.mkdir(path, mode)
            os.chown(path, account.pw_uid, web_gid if folder == "public_html" else account.pw_gid)
            os.chmod(path, mode)
        configure_file_manager_permissions(username, account)
        create_database_login(username, database_username, database_password)
        return {"ok": True, "username": username, "home": os_home, "hosting_root": home, "database_username": database_username, "status": "created"}
    except Exception:
        if user_created:
            try:
                run(["/usr/sbin/userdel", username])
            except Exception:
                pass
        if os.path.isdir(home) and not os.path.islink(home):
            shutil.rmtree(home, ignore_errors=True)
        if os.path.isdir(os_home) and not os.path.islink(os_home):
            shutil.rmtree(os_home, ignore_errors=True)
        raise


def hosting_php_pool_paths(username):
    pool_file = f"/etc/php/{PHP_FPM_VERSION}/fpm/pool.d/hosting-{username}.conf"
    fpm_socket = f"/run/php/php{PHP_FPM_VERSION}-fpm-{username}.sock"
    return pool_file, fpm_socket


def create_user_php_pool(username, account):
    pool_file, fpm_socket = hosting_php_pool_paths(username)
    if os.path.lexists(pool_file):
        if os.path.islink(pool_file) or not os.path.isfile(pool_file):
            raise ProvisioningError("PHP-FPM pool path is not a regular file")
        return pool_file, fpm_socket, False

    home = os_home_path(username)
    pool = f"""[hosting_{username}]
user = {username}
group = {username}
listen = {fpm_socket}
listen.owner = {username}
listen.group = www-data
listen.mode = 0660
pm = ondemand
pm.max_children = 2
pm.process_idle_timeout = 10s
pm.max_requests = 500
clear_env = yes
security.limit_extensions = .php
php_admin_flag[display_errors] = off
php_admin_flag[log_errors] = on
php_admin_value[memory_limit] = 96M
php_admin_value[max_execution_time] = 60
php_admin_value[upload_max_filesize] = 16M
php_admin_value[post_max_size] = 20M
php_admin_value[error_log] = {home}/logs/php-error.log
php_admin_value[open_basedir] = {home}:/usr/share/php
php_admin_value[session.save_path] = {home}/tmp
php_admin_value[upload_tmp_dir] = {home}/tmp
php_admin_value[sys_temp_dir] = {home}/tmp
"""
    write_config(pool_file, pool)
    return pool_file, fpm_socket, True


def validate_domain_payload(payload):
    username = validate_os_username(payload)
    domain_id = payload.get("domain_id")
    if type(domain_id) is not int or domain_id < 1:
        raise ProvisioningError("invalid domain id")
    subdomain = payload.get("subdomain")
    if not isinstance(subdomain, str) or not SUBDOMAIN_RE.fullmatch(subdomain):
        raise ProvisioningError("invalid subdomain")
    root_domain = payload.get("root_domain")
    if not isinstance(root_domain, str) or root_domain.lower() not in hosting_root_domains():
        raise ProvisioningError("root domain is not configured for hosting")
    if not DOMAIN_RE.fullmatch(root_domain.lower()):
        raise ProvisioningError("invalid root domain")
    relative_root = payload.get("document_root", subdomain)
    if (not isinstance(relative_root, str) or len(relative_root) > 180
            or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", relative_root)):
        raise ProvisioningError("invalid document root")
    runtime = payload.get("runtime")
    if runtime not in {"static", "php"}:
        raise ProvisioningError("invalid runtime")
    return username, domain_id, subdomain, root_domain.lower(), relative_root, runtime


def create_domain(payload):
    username, domain_id, subdomain, root_domain, relative_root, runtime = validate_domain_payload(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")

    try:
        account = pwd.getpwnam(username)
        private_group = grp.getgrnam(username)
    except KeyError as error:
        raise ProvisioningError("hosting Linux account does not exist") from error
    home = os_home_path(username)
    hosting_home = hosting_home_path(username)
    public_html = public_html_path(username)
    if (account.pw_dir != home or account.pw_shell != "/usr/sbin/nologin"
            or account.pw_gid != private_group.gr_gid):
        raise ProvisioningError("Linux account is not a managed hosting user")
    for directory in (home, public_html, hosting_home):
        if os.path.islink(directory) or not os.path.isdir(directory) or os.stat(directory).st_uid != account.pw_uid:
            raise ProvisioningError("hosting directory is missing or unsafe")

    domain = f"{subdomain}.{root_domain}"
    document_root = os.path.join(public_html, *relative_root.split("/"))
    created_directories = []
    current_path = public_html
    web_gid = grp.getgrnam("www-data").gr_gid
    try:
        for segment in relative_root.split("/"):
            current_path = os.path.join(current_path, segment)
            if os.path.islink(current_path):
                raise ProvisioningError("document root cannot contain symbolic links")
            if os.path.lexists(current_path):
                if not os.path.isdir(current_path) or os.stat(current_path).st_uid != account.pw_uid:
                    raise ProvisioningError("document root already exists and is not owned by this user")
            else:
                os.mkdir(current_path, 0o2750)
                os.chown(current_path, account.pw_uid, web_gid)
                os.chmod(current_path, 0o2750)
                created_directories.append(current_path)
        if created_directories:
            configure_file_manager_permissions(username, account)
    except Exception:
        for path in reversed(created_directories):
            try:
                os.rmdir(path)
            except OSError:
                pass
        raise

    nginx_available = f"/etc/nginx/sites-available/{domain}.conf"
    nginx_enabled = f"/etc/nginx/sites-enabled/{domain}.conf"
    if os.path.lexists(nginx_available) or os.path.lexists(nginx_enabled):
        for path in reversed(created_directories):
            try:
                os.rmdir(path)
            except OSError:
                pass
        raise ProvisioningError("domain configuration already exists")

    pool_file = None
    fpm_socket = None
    pool_created = False
    config_created = False
    enabled_created = False
    if runtime == "php":
        pool_file, fpm_socket, pool_created = create_user_php_pool(username, account)

    if runtime == "php":
        php_location = f"""
    location ~ \\.php$ {{
        try_files $uri =404;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param HTTP_PROXY \"\";
        fastcgi_pass unix:{fpm_socket};
    }}
"""
        index = "index.php index.html"
        route_fallback = "try_files $uri $uri/ /index.php?$query_string;"
    else:
        php_location = """
    location ~* \\.php(?:$|/) {
        return 404;
    }
"""
        index = "index.html"
        route_fallback = "try_files $uri $uri/ =404;"

    vhost = f"""server {{
    listen 127.0.0.1:8000;
    server_name {domain};
    root {document_root};
    index {index};
    server_tokens off;
    autoindex off;

    location / {{
        {route_fallback}
    }}

    location ~ /\\.(?!well-known).* {{
        deny all;
    }}

    location ~* \\.(?:bak|conf|dist|env|ini|log|sh|sql|swp)$ {{
        deny all;
    }}
{php_location}}}
"""

    try:
        write_config(nginx_available, vhost)
        config_created = True
        os.symlink(nginx_available, nginx_enabled)
        enabled_created = True
        if pool_created:
            run([f"/usr/sbin/php-fpm{PHP_FPM_VERSION}", "-t"])
        run(["/usr/sbin/nginx", "-t"])
        if pool_created:
            schedule_php_fpm_reload()
        run(["/usr/bin/systemctl", "reload", "nginx"])
    except Exception:
        if enabled_created:
            try:
                os.unlink(nginx_enabled)
            except FileNotFoundError:
                pass
        if config_created:
            try:
                os.unlink(nginx_available)
            except FileNotFoundError:
                pass
        if pool_created and pool_file:
            try:
                os.unlink(pool_file)
            except FileNotFoundError:
                pass
        for path in reversed(created_directories):
            try:
                os.rmdir(path)
            except OSError:
                pass
        raise

    return {
        "ok": True,
        "domain_id": domain_id,
        "username": username,
        "domain": domain,
        "document_root": document_root,
        "runtime": runtime,
        "status": "active",
    }


def delete_domain(payload):
    username = validate_os_username(payload)
    domain_id = payload.get("domain_id")
    if type(domain_id) is not int or domain_id < 1:
        raise ProvisioningError("invalid domain id")
    domain = validate_hosting_domain(payload.get("domain")) if payload.get("domain") is not None else None
    changed = remove_managed_domain_config(username, domain_id, domain)
    if changed:
        run(["/usr/sbin/nginx", "-t"])
        run(["/usr/bin/systemctl", "reload", "nginx"])
    return {"ok": True, "username": username, "domain_id": domain_id, "status": "disabled"}


def update_domain_root(payload):
    username = validate_os_username(payload)
    domain_id = payload.get("domain_id")
    if type(domain_id) is not int or domain_id < 1:
        raise ProvisioningError("invalid domain id")
    domain = validate_hosting_domain(payload.get("domain"))
    relative_root = payload.get("document_root")
    if (not isinstance(relative_root, str) or len(relative_root) > 180
            or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", relative_root)):
        raise ProvisioningError("invalid document root")

    try:
        account = pwd.getpwnam(username)
        private_group = grp.getgrnam(username)
    except KeyError as error:
        raise ProvisioningError("hosting Linux account does not exist") from error
    public_html = public_html_path(username)
    if (account.pw_dir != os_home_path(username) or account.pw_shell != "/usr/sbin/nologin"
            or account.pw_gid != private_group.gr_gid or os.path.islink(public_html)
            or not os.path.isdir(public_html) or os.stat(public_html).st_uid != account.pw_uid):
        raise ProvisioningError("hosting document root is missing or unsafe")

    config_paths = [
        (f"/etc/nginx/sites-available/{domain}.conf", f"/etc/nginx/sites-enabled/{domain}.conf"),
        (f"/etc/nginx/sites-available/hosting-domain-{domain_id}.conf", f"/etc/nginx/sites-enabled/hosting-domain-{domain_id}.conf"),
    ]
    existing_configs = [(available, enabled) for available, enabled in config_paths if os.path.lexists(available) or os.path.lexists(enabled)]
    if len(existing_configs) != 1:
        raise ProvisioningError("domain configuration is missing or ambiguous")
    available, enabled = existing_configs[0]
    if (os.path.islink(available) or not os.path.isfile(available) or not os.path.islink(enabled)
            or os.path.realpath(enabled) != os.path.realpath(available)):
        raise ProvisioningError("domain configuration path is unsafe")

    try:
        with open(available, encoding="utf-8") as config_file:
            previous_config = config_file.read()
    except OSError as error:
        raise ProvisioningError("could not inspect domain configuration") from error
    server_names = [line.strip()[12:].rstrip(";").strip() for line in previous_config.splitlines() if line.strip().startswith("server_name ")]
    root_lines = [line.strip()[5:].rstrip(";").strip() for line in previous_config.splitlines() if line.strip().startswith("root ")]
    public_prefix = public_html + "/"
    if len(server_names) != 1 or server_names[0] != domain or len(root_lines) != 1 or not root_lines[0].startswith(public_prefix):
        raise ProvisioningError("domain configuration does not belong to this user")
    current_relative_root = root_lines[0][len(public_prefix):]
    if (not current_relative_root or len(current_relative_root) > 180
            or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", current_relative_root)):
        raise ProvisioningError("current domain folder is invalid")

    target_root = os.path.join(public_html, *relative_root.split("/"))
    created_directories = []
    current_path = public_html
    web_gid = grp.getgrnam("www-data").gr_gid
    try:
        for segment in relative_root.split("/"):
            current_path = os.path.join(current_path, segment)
            if os.path.islink(current_path):
                raise ProvisioningError("document root cannot contain symbolic links")
            if os.path.lexists(current_path):
                if not os.path.isdir(current_path) or os.stat(current_path).st_uid != account.pw_uid:
                    raise ProvisioningError("document root exists and is not owned by this user")
            else:
                os.mkdir(current_path, 0o2750)
                os.chown(current_path, account.pw_uid, web_gid)
                os.chmod(current_path, 0o2750)
                created_directories.append(current_path)
        if created_directories:
            configure_file_manager_permissions(username, account)

        new_config, replacements = re.subn(
            r"(?m)^(\s*root\s+)[^;]+;\s*$",
            lambda match: f"{match.group(1)}{target_root};",
            previous_config,
        )
        if replacements != 1:
            raise ProvisioningError("domain configuration must have exactly one document root")
        write_config(available, new_config)
        try:
            run(["/usr/sbin/nginx", "-t"])
            run(["/usr/bin/systemctl", "reload", "nginx"])
        except Exception:
            write_config(available, previous_config)
            try:
                run(["/usr/sbin/nginx", "-t"])
                run(["/usr/bin/systemctl", "reload", "nginx"])
            except Exception:
                pass
            raise
    except Exception:
        for path in reversed(created_directories):
            try:
                os.rmdir(path)
            except OSError:
                pass
        raise

    return {"ok": True, "domain_id": domain_id, "domain": domain, "document_root": target_root, "status": "updated"}


def validate_user_databases(username, databases):
    if not isinstance(databases, list) or len(databases) > 100:
        raise ProvisioningError("invalid database cleanup list")
    database_prefixes = (username.lower() + "_", "hp" + hashlib.sha256(username.encode()).hexdigest()[:8] + "_")
    user_prefix = "h" + hashlib.sha256(username.encode()).hexdigest()[:10] + "_"
    validated = []
    seen_names = set()
    seen_users = set()
    for item in databases:
        if not isinstance(item, dict):
            raise ProvisioningError("invalid database cleanup entry")
        name = item.get("database_name")
        db_user = item.get("database_username")
        if (not isinstance(name, str) or not re.fullmatch(r"[a-z_][a-z0-9_-]{2,63}", name)
                or not name.startswith(database_prefixes)):
            raise ProvisioningError("database name does not belong to this hosting user")
        same_name_user = isinstance(db_user, str) and db_user == name and len(db_user) <= 32
        legacy_user = (isinstance(db_user, str) and re.fullmatch(r"[a-z][a-z0-9_]{2,31}", db_user)
                       and db_user.startswith(user_prefix))
        if not (same_name_user or legacy_user):
            raise ProvisioningError("database username does not belong to this hosting user")
        if name in seen_names or db_user in seen_users:
            raise ProvisioningError("duplicate database cleanup entry")
        seen_names.add(name)
        seen_users.add(db_user)
        validated.append((name, db_user))
    return validated


def validate_database_payload(payload):
    username = validate_os_username(payload)
    database_name = payload.get("database_name")
    database_username = payload.get("database_username")
    database_prefixes = (username.lower() + "_", "hp" + hashlib.sha256(username.encode()).hexdigest()[:8] + "_")
    user_prefix = "h" + hashlib.sha256(username.encode()).hexdigest()[:10] + "_"
    if (not isinstance(database_name, str)
            or not re.fullmatch(r"[a-z_][a-z0-9_-]{2,63}", database_name)
            or not database_name.startswith(database_prefixes)):
        raise ProvisioningError("database name does not belong to this hosting user")
    same_name_user = (isinstance(database_username, str) and database_username == database_name
                      and len(database_username) <= 32)
    legacy_user = (isinstance(database_username, str)
                   and re.fullmatch(r"[a-z][a-z0-9_]{2,31}", database_username)
                   and database_username.startswith(user_prefix))
    if not (same_name_user or legacy_user):
        raise ProvisioningError("database username does not belong to this hosting user")
    return database_name, database_username


def create_hosting_database(payload):
    database_name, database_username = validate_database_payload(payload)
    if database_name != database_username or len(database_name) > 32:
        raise ProvisioningError("new database name and username must match and be at most 32 characters")
    password = payload.get("database_password")
    if not isinstance(password, str) or len(password) < 12 or len(password) > 256 or "\x00" in password:
        raise ProvisioningError("database password is invalid")
    phpmyadmin_username = payload.get("phpmyadmin_username")
    if phpmyadmin_username is not None:
        expected_phpmyadmin_user = "h" + hashlib.sha256(payload["username"].encode()).hexdigest()[:10]
        if phpmyadmin_username != expected_phpmyadmin_user:
            raise ProvisioningError("phpMyAdmin account does not belong to this hosting user")
    quoted_name = f"`{database_name}`"
    quoted_user = sql_string(database_username)
    database_created = False
    user_created = False
    phpmyadmin_granted = False
    try:
        database_sql(f"CREATE DATABASE {quoted_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n")
        database_created = True
        database_sql(f"CREATE USER {quoted_user}@'localhost' IDENTIFIED BY {sql_string(password)};\n")
        user_created = True
        database_sql(f"GRANT ALL PRIVILEGES ON {quoted_name}.* TO {quoted_user}@'localhost';\nFLUSH PRIVILEGES;\n")
        if phpmyadmin_username:
            database_sql(f"GRANT ALL PRIVILEGES ON {quoted_name}.* TO {sql_string(phpmyadmin_username)}@'localhost';\nFLUSH PRIVILEGES;\n")
            phpmyadmin_granted = True
    except Exception:
        try:
            if phpmyadmin_granted:
                database_sql(f"REVOKE ALL PRIVILEGES ON {quoted_name}.* FROM {sql_string(phpmyadmin_username)}@'localhost';\n")
            if user_created:
                database_sql(f"DROP USER IF EXISTS {quoted_user}@'localhost';\n")
            if database_created:
                database_sql(f"DROP DATABASE IF EXISTS {quoted_name};\n")
        except Exception:
            pass
        raise
    return {"ok": True, "database_name": database_name, "database_username": database_username}


def delete_hosting_database(payload):
    username = validate_os_username(payload)
    database_name, database_username = validate_database_payload(payload)
    phpmyadmin_username = payload.get("phpmyadmin_username")
    expected_phpmyadmin_user = "h" + hashlib.sha256(username.encode()).hexdigest()[:10]
    if phpmyadmin_username is not None and phpmyadmin_username != expected_phpmyadmin_user:
        raise ProvisioningError("phpMyAdmin account does not belong to this hosting user")
    if phpmyadmin_username:
        grant_exists = database_sql(
            "SELECT COUNT(*) FROM mysql.db WHERE User=" + sql_string(phpmyadmin_username)
            + " AND Db=" + sql_string(database_name) + ";\n"
        )
        if grant_exists.isdigit() and int(grant_exists) > 0:
            database_sql(
                f"REVOKE ALL PRIVILEGES ON `{database_name}`.* FROM {sql_string(phpmyadmin_username)}@'localhost';\n"
            )
    database_sql(
        f"DROP USER IF EXISTS {sql_string(database_username)}@'localhost';\n"
        f"DROP DATABASE IF EXISTS `{database_name}`;\n"
    )
    return {"ok": True, "database_name": database_name, "status": "deleted"}


def change_hosting_database_password(payload):
    _database_name, database_username = validate_database_payload(payload)
    password = payload.get("database_password")
    if not isinstance(password, str) or len(password) < 12 or len(password) > 256 or "\x00" in password:
        raise ProvisioningError("database password is invalid")
    database_sql(
        f"ALTER USER {sql_string(database_username)}@'localhost' IDENTIFIED BY {sql_string(password)};\n"
        "FLUSH PRIVILEGES;\n"
    )
    return {"ok": True, "database_username": database_username, "status": "password_changed"}


def validate_github_repository_payload(payload):
    username = validate_os_username(payload)
    repository_url = payload.get("repository_url")
    if not isinstance(repository_url, str):
        raise ProvisioningError("GitHub repository URL is invalid")
    match = re.fullmatch(
        r"https://github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,100})(?:\.git)?/?",
        repository_url,
        re.IGNORECASE,
    )
    if not match or match.group(2) in {".", ".."}:
        raise ProvisioningError("only public GitHub HTTPS repositories are supported")
    repository_url = f"https://github.com/{match.group(1)}/{match.group(2).removesuffix('.git')}.git"

    branch = payload.get("branch")
    if (not isinstance(branch, str) or len(branch) > 100
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}", branch)
            or ".." in branch or "//" in branch or branch.endswith("/") or "@{" in branch):
        raise ProvisioningError("Git branch is invalid")
    run(["/usr/bin/git", "check-ref-format", "--branch", branch])

    relative_root = payload.get("document_root")
    if (not isinstance(relative_root, str) or len(relative_root) > 180
            or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", relative_root)):
        raise ProvisioningError("repository folder must be inside public_html")
    return username, repository_url, branch, relative_root


def run_as_hosting_user(username, args, timeout=300):
    account = pwd.getpwnam(username)
    environment = {
        "HOME": account.pw_dir,
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    result = subprocess.run(
        ["/usr/sbin/runuser", "-u", username, "--", *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
        env=environment,
    )
    if result.returncode != 0:
        detail = result.stderr.strip()
        suffix = f": {detail[-1200:]}" if detail else ""
        raise ProvisioningError(f"git operation failed{suffix}")
    return result.stdout.strip()


def github_repository_paths(username, relative_root):
    try:
        account = pwd.getpwnam(username)
        private_group = grp.getgrnam(username)
    except KeyError as error:
        raise ProvisioningError("hosting Linux account does not exist") from error
    public_html = public_html_path(username)
    if (account.pw_dir != os_home_path(username) or account.pw_shell != "/usr/sbin/nologin"
            or account.pw_gid != private_group.gr_gid or os.path.islink(public_html)
            or not os.path.isdir(public_html) or os.stat(public_html).st_uid != account.pw_uid):
        raise ProvisioningError("hosting public directory is missing or unsafe")

    current_path = public_html
    segments = relative_root.split("/")
    web_gid = grp.getgrnam("www-data").gr_gid
    for segment in segments[:-1]:
        current_path = os.path.join(current_path, segment)
        if os.path.islink(current_path):
            raise ProvisioningError("repository path cannot contain symbolic links")
        if os.path.lexists(current_path):
            if not os.path.isdir(current_path) or os.stat(current_path).st_uid != account.pw_uid:
                raise ProvisioningError("repository parent folder is not owned by this user")
        else:
            os.mkdir(current_path, 0o2750)
            os.chown(current_path, account.pw_uid, web_gid)
            os.chmod(current_path, 0o2750)
        run(["/usr/bin/setfacl", "-m", "u:www-data:--x", current_path])

    target = os.path.join(public_html, *segments)
    if os.path.commonpath([public_html, target]) != public_html:
        raise ProvisioningError("repository path escapes public_html")
    return account, public_html, target


def apply_github_web_permissions(username, account, target):
    run(["/usr/bin/setfacl", "-R", "-m", "u:hosting-panel:rwX,u:www-data:rX", target])
    run(["/usr/bin/find", target, "-type", "d", "-exec", "/usr/bin/setfacl", "-d", "-m", "u:hosting-panel:rwx,u:www-data:r-X", "{}", "+"])


def github_clone(payload):
    username, repository_url, branch, relative_root = validate_github_repository_payload(payload)
    account, _public_html, target = github_repository_paths(username, relative_root)
    target_preexisting = os.path.lexists(target)
    if target_preexisting:
        if (os.path.islink(target) or not os.path.isdir(target) or os.stat(target).st_uid != account.pw_uid
                or next(os.scandir(target), None) is not None):
            raise ProvisioningError("repository target must be a new or empty folder owned by this user")
    try:
        run_as_hosting_user(username, [
            "/usr/bin/git", "-c", "core.symlinks=false", "clone", "--depth", "1",
            "--single-branch", "--branch", branch, repository_url, target,
        ])
        run_as_hosting_user(username, ["/usr/bin/git", "-C", target, "config", "core.symlinks", "false"])
        apply_github_web_permissions(username, account, target)
    except Exception:
        if os.path.isdir(target) and not os.path.islink(target) and os.stat(target).st_uid == account.pw_uid:
            if target_preexisting:
                for name in os.listdir(target):
                    path = os.path.join(target, name)
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        try:
                            os.unlink(path)
                        except OSError:
                            pass
            else:
                shutil.rmtree(target, ignore_errors=True)
        raise
    return {"ok": True, "repository_url": repository_url, "branch": branch, "document_root": relative_root, "status": "cloned"}


def github_pull(payload):
    username, repository_url, branch, relative_root = validate_github_repository_payload(payload)
    account, _public_html, target = github_repository_paths(username, relative_root)
    if os.path.islink(target) or not os.path.isdir(target) or os.stat(target).st_uid != account.pw_uid:
        raise ProvisioningError("repository folder is missing or unsafe")
    top_level = run_as_hosting_user(username, ["/usr/bin/git", "-C", target, "rev-parse", "--show-toplevel"])
    if os.path.realpath(top_level) != os.path.realpath(target):
        raise ProvisioningError("target folder is not the repository root")
    remote = run_as_hosting_user(username, ["/usr/bin/git", "-C", target, "remote", "get-url", "origin"])
    if remote.removesuffix(".git").rstrip("/").lower() != repository_url.removesuffix(".git").rstrip("/").lower():
        raise ProvisioningError("repository remote does not match the saved GitHub repository")
    run_as_hosting_user(username, ["/usr/bin/git", "-C", target, "config", "core.symlinks", "false"])
    run_as_hosting_user(username, [
        "/usr/bin/git", "-C", target, "-c", "core.symlinks=false", "pull", "--ff-only", "origin", branch,
    ])
    apply_github_web_permissions(username, account, target)
    return {"ok": True, "repository_url": repository_url, "branch": branch, "document_root": relative_root, "status": "pulled"}


def remove_managed_config(path, expected_target=None):
    if not os.path.lexists(path):
        return False
    if os.path.islink(path):
        if expected_target is None or os.path.realpath(path) != os.path.realpath(expected_target):
            raise ProvisioningError("refusing to remove an unexpected configuration symlink")
        os.unlink(path)
        return True
    if not os.path.isfile(path):
        raise ProvisioningError("refusing to remove a non-file configuration path")
    os.unlink(path)
    return True


def validate_hosting_domain(domain):
    if not isinstance(domain, str) or not DOMAIN_RE.fullmatch(domain.lower()):
        raise ProvisioningError("invalid hosting domain")
    subdomain, root_domain = domain.lower().split(".", 1)
    if not SUBDOMAIN_RE.fullmatch(subdomain) or root_domain not in hosting_root_domains():
        raise ProvisioningError("hosting domain is not configured")
    return domain.lower()


def remove_managed_domain_config(username, domain_id, domain=None):
    legacy_available = f"/etc/nginx/sites-available/hosting-domain-{domain_id}.conf"
    paths = []
    if domain is not None:
        paths.append((f"/etc/nginx/sites-available/{domain}.conf", f"/etc/nginx/sites-enabled/{domain}.conf"))
    paths.append((legacy_available, f"/etc/nginx/sites-enabled/hosting-domain-{domain_id}.conf"))
    changed = False
    for available, enabled in paths:
        if os.path.isfile(available) and not os.path.islink(available):
            try:
                with open(available, encoding="utf-8") as config_file:
                    contents = config_file.read()
            except OSError as error:
                raise ProvisioningError("could not inspect managed domain configuration") from error
            root_prefix = public_html_path(username) + "/"
            root_lines = [line.strip()[5:].rstrip(";").strip() for line in contents.splitlines() if line.strip().startswith("root ")]
            if len(root_lines) != 1 or not root_lines[0].startswith(root_prefix):
                raise ProvisioningError("domain configuration does not belong to this user")
            relative_root = root_lines[0][len(root_prefix):]
            if (len(relative_root) > 180
                    or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", relative_root)):
                raise ProvisioningError("domain configuration has an invalid document root")
        changed = remove_managed_config(enabled, available) or changed
        changed = remove_managed_config(available) or changed
    return changed


def validate_domain_ids(domain_ids):
    if not isinstance(domain_ids, list) or len(domain_ids) > 100:
        raise ProvisioningError("invalid domain cleanup list")
    result = []
    seen = set()
    for entry in domain_ids:
        if isinstance(entry, dict):
            domain_id = entry.get("id")
            domain = validate_hosting_domain(entry.get("domain"))
        else:
            domain_id = entry
            domain = None
        if type(domain_id) is not int or domain_id < 1 or domain_id in seen:
            raise ProvisioningError("invalid domain cleanup entry")
        seen.add(domain_id)
        result.append((domain_id, domain))
    return result


def delete_hosting_user(payload):
    username = validate_os_username(payload)
    databases = validate_user_databases(username, payload.get("databases", []))
    domain_ids = validate_domain_ids(payload.get("domains", []))
    database_account = payload.get("database_account")
    expected_database_account = "h" + hashlib.sha256(username.encode()).hexdigest()[:10]
    if database_account is not None and database_account != expected_database_account:
        raise ProvisioningError("database login does not belong to this hosting user")
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")

    os_home = os_home_path(username)
    hosting_home = hosting_home_path(username)
    validate_home_root()
    if os.path.islink(HOSTING_ROOT):
        raise ProvisioningError("hosting root cannot be a symbolic link")
    hosting_root_stat = os.stat(HOSTING_ROOT)
    if not os.path.isdir(HOSTING_ROOT) or hosting_root_stat.st_uid != 0 or hosting_root_stat.st_mode & 0o022:
        raise ProvisioningError("hosting root must be a root-owned directory not writable by other users")
    account = None
    try:
        account = pwd.getpwnam(username)
    except KeyError:
        pass

    if account is not None:
        try:
            private_group = grp.getgrnam(username)
        except KeyError as error:
            raise ProvisioningError("Linux account is missing its private hosting group") from error
        if (account.pw_dir != os_home or account.pw_shell != "/usr/sbin/nologin"
                or account.pw_gid != private_group.gr_gid):
            raise ProvisioningError("refusing to delete a non-hosting Linux account")

    for path in (os_home, hosting_home):
        if os.path.lexists(path) and (os.path.islink(path) or not os.path.isdir(path)):
            raise ProvisioningError("refusing to delete an unsafe hosting directory")
        if account is not None and os.path.isdir(path) and os.stat(path).st_uid != account.pw_uid:
            raise ProvisioningError("hosting directory is not owned by the matching Linux user")

    nginx_available = f"/etc/nginx/sites-available/hosting-{username}.conf"
    nginx_enabled = f"/etc/nginx/sites-enabled/hosting-{username}.conf"
    pool_file = f"/etc/php/{PHP_FPM_VERSION}/fpm/pool.d/hosting-{username}.conf"
    nginx_changed = remove_managed_config(nginx_enabled, nginx_available)
    nginx_changed = remove_managed_config(nginx_available) or nginx_changed
    for domain_id, domain in domain_ids:
        nginx_changed = remove_managed_domain_config(username, domain_id, domain) or nginx_changed
    pool_changed = remove_managed_config(pool_file)

    if nginx_changed:
        run(["/usr/sbin/nginx", "-t"])
        run(["/usr/bin/systemctl", "reload", "nginx"])
    if pool_changed:
        run([f"/usr/sbin/php-fpm{PHP_FPM_VERSION}", "-t"])
        schedule_php_fpm_reload()

    for database_name, database_username in databases:
        database_sql(f"DROP USER IF EXISTS {sql_string(database_username)}@'localhost';\n")
        database_sql(f"DROP DATABASE IF EXISTS `{database_name}`;\n")
    if database_account:
        database_sql(f"DROP USER IF EXISTS {sql_string(database_account)}@'localhost';\n")

    if account is not None:
        run(["/usr/sbin/userdel", username])
    try:
        private_group = grp.getgrnam(username)
    except KeyError:
        private_group = None
    if private_group is not None:
        group_in_use = private_group.gr_mem or any(user.pw_gid == private_group.gr_gid for user in pwd.getpwall())
        if not group_in_use:
            try:
                run(["/usr/sbin/groupdel", username])
            except ProvisioningError:
                pass
    for path in (os_home, hosting_home):
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)

    return {"ok": True, "username": username, "status": "deleted"}


def process_connection(conn):
    credentials = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    _pid, uid, _gid = struct.unpack("3i", credentials)
    if uid != ALLOWED_UID:
        raise ProvisioningError("caller is not authorized")

    raw = bytearray()
    while len(raw) <= MAX_REQUEST:
        chunk = conn.recv(min(4096, MAX_REQUEST + 1 - len(raw)))
        if not chunk or b"\n" in chunk:
            if chunk:
                raw.extend(chunk.split(b"\n", 1)[0])
            break
        raw.extend(chunk)
    if len(raw) > MAX_REQUEST:
        raise ProvisioningError("request too large")

    payload = json.loads(raw.decode("utf-8"))
    action = payload.get("action")
    if action == "create_account":
        result = create_account(payload)
    elif action == "create_user":
        result = create_hosting_user(payload)
    elif action == "create_domain":
        result = create_domain(payload)
    elif action == "delete_domain":
        result = delete_domain(payload)
    elif action == "update_domain_root":
        result = update_domain_root(payload)
    elif action == "create_database":
        result = create_hosting_database(payload)
    elif action == "delete_database":
        result = delete_hosting_database(payload)
    elif action == "change_database_password":
        result = change_hosting_database_password(payload)
    elif action == "github_clone":
        result = github_clone(payload)
    elif action == "github_pull":
        result = github_pull(payload)
    elif action == "delete_user":
        result = delete_hosting_user(payload)
    else:
        raise ProvisioningError("unsupported provisioning action")
    conn.sendall(json.dumps(result, separators=(",", ":")).encode("utf-8") + b"\n")


def main():
    if os.geteuid() != 0:
        print("The provisioner service must run as root.", file=sys.stderr)
        return 1
    if os.path.exists(SOCKET_PATH):
        os.unlink(SOCKET_PATH)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(SOCKET_PATH)
    os.chmod(SOCKET_PATH, 0o660)
    group_name = os.environ.get("PROVISIONER_GROUP", "hosting-panel")
    os.chown(SOCKET_PATH, 0, grp.getgrnam(group_name).gr_gid)
    server.listen(16)
    while True:
        conn, _ = server.accept()
        with conn:
            try:
                conn.settimeout(5)
                process_connection(conn)
            except Exception as error:
                message = str(error) if isinstance(error, ProvisioningError) else "provisioning failed"
                try:
                    conn.sendall(json.dumps({"ok": False, "error": message}).encode("utf-8") + b"\n")
                except OSError:
                    pass


if __name__ == "__main__":
    raise SystemExit(main())
