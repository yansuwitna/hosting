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
ALLOWED_UID = int(os.environ.get("PROVISIONER_ALLOWED_UID", "-1"))
MAX_REQUEST = 16_384
USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{2,31}$")
SUBDOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,48}[a-z0-9])$")
DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
RESERVED_USERS = {"root", "www-data", "nobody", "mysql", "postgres", "daemon", "bin", "sys", "sync"}
HOSTING_DOMAIN = os.environ.get("HOSTING_DOMAIN", "tkj-smkn1abang.my.id").lower()
PHP_FPM_VERSION = os.environ.get("PHP_FPM_VERSION", "8.3")


class ProvisioningError(Exception):
    pass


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
        detail = result.stderr.strip().splitlines()
        suffix = f": {detail[-1][:240]}" if detail else ""
        raise ProvisioningError(f"system operation failed ({os.path.basename(args[0])}){suffix}")
    return result.stdout.strip()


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
            run(["/usr/bin/systemctl", "reload", f"php{PHP_FPM_VERSION}-fpm"])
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
                run(["/usr/bin/systemctl", "reload", f"php{PHP_FPM_VERSION}-fpm"])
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
                    run(["/usr/bin/systemctl", "reload", f"php{PHP_FPM_VERSION}-fpm"])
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


def create_hosting_user(payload):
    username = validate_os_username(payload)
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
        return {"ok": True, "username": username, "home": os_home, "hosting_root": hosting_home, "status": "already-created"}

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
        return {"ok": True, "username": username, "home": os_home, "hosting_root": home, "status": "created"}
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


def validate_user_databases(username, databases):
    if not isinstance(databases, list) or len(databases) > 100:
        raise ProvisioningError("invalid database cleanup list")
    database_prefix = "hp" + hashlib.sha256(username.encode()).hexdigest()[:8] + "_"
    user_prefix = "h" + hashlib.sha256(username.encode()).hexdigest()[:10] + "_"
    validated = []
    seen_names = set()
    seen_users = set()
    for item in databases:
        if not isinstance(item, dict):
            raise ProvisioningError("invalid database cleanup entry")
        name = item.get("database_name")
        db_user = item.get("database_username")
        if (not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_]{2,63}", name)
                or not name.startswith(database_prefix)):
            raise ProvisioningError("database name does not belong to this hosting user")
        if (not isinstance(db_user, str) or not re.fullmatch(r"[a-z][a-z0-9_]{2,31}", db_user)
                or not db_user.startswith(user_prefix)):
            raise ProvisioningError("database username does not belong to this hosting user")
        if name in seen_names or db_user in seen_users:
            raise ProvisioningError("duplicate database cleanup entry")
        seen_names.add(name)
        seen_users.add(db_user)
        validated.append((name, db_user))
    return validated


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


def delete_hosting_user(payload):
    username = validate_os_username(payload)
    databases = validate_user_databases(username, payload.get("databases", []))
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
    pool_changed = remove_managed_config(pool_file)

    if nginx_changed:
        run(["/usr/sbin/nginx", "-t"])
        run(["/usr/bin/systemctl", "reload", "nginx"])
    if pool_changed:
        run([f"/usr/sbin/php-fpm{PHP_FPM_VERSION}", "-t"])
        run(["/usr/bin/systemctl", "reload", f"php{PHP_FPM_VERSION}-fpm"])

    for database_name, database_username in databases:
        database_sql(f"DROP USER IF EXISTS {sql_string(database_username)}@'localhost';\n")
        database_sql(f"DROP DATABASE IF EXISTS `{database_name}`;\n")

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
