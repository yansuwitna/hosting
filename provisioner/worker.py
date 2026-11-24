#!/usr/bin/env python3
"""Small, allow-listed root helper for hosting account provisioning."""

import json
import grp
import hashlib
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import pwd
import re
import secrets
import select
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback

SOCKET_PATH = os.environ.get("PROVISIONER_SOCKET", "/run/hosting-provisioner.sock")
HOSTING_ROOT = os.environ.get("HOSTING_ROOT", "/srv/hosting")
PUBLIC_ROOT = os.environ.get("HOSTING_PUBLIC_ROOT", "/home")
HOSTING_ENV_FILE = os.environ.get("HOSTING_ENV_FILE", "/var/www/html/.env")
ALLOWED_UID = int(os.environ.get("PROVISIONER_ALLOWED_UID", "-1"))
MAX_REQUEST = 65_536
SYSTEM_CONFIG_LOCK = threading.Lock()
USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{2,31}$")
SUBDOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,61}[a-z0-9])$")
DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
RESERVED_USERS = {
    "root", "www-data", "nginx", "http", "wwwrun", "apache", "hosting-panel",
    "nobody", "mysql", "postgres", "daemon", "bin", "sys", "sync",
}
HOSTING_DOMAIN = os.environ.get("HOSTING_DOMAIN", "tkj-smkn1abang.my.id").lower()
PHP_FPM_VERSION = os.environ.get("PHP_FPM_VERSION", "8.3")

SYSTEMCTL_BINS = ("/usr/bin/systemctl", "/bin/systemctl")
JOURNALCTL_BINS = ("/usr/bin/journalctl", "/bin/journalctl")
SYSTEMD_RUN_BINS = ("/usr/bin/systemd-run", "/bin/systemd-run")
MARIADB_BINS = ("/usr/bin/mariadb", "/usr/bin/mysql")
SETFACL_BINS = ("/usr/bin/setfacl", "/bin/setfacl")
FIND_BINS = ("/usr/bin/find", "/bin/find")
TIMEOUT_BINS = ("/usr/bin/timeout", "/bin/timeout")
BASH_BINS = ("/bin/bash", "/usr/bin/bash")
NGINX_BINS = ("/usr/sbin/nginx", "/usr/bin/nginx", "/sbin/nginx")
USERADD_BINS = ("/usr/sbin/useradd", "/usr/bin/useradd", "/sbin/useradd")
USERDEL_BINS = ("/usr/sbin/userdel", "/usr/bin/userdel", "/sbin/userdel")
GROUPDEL_BINS = ("/usr/sbin/groupdel", "/usr/bin/groupdel", "/sbin/groupdel")
NOLOGIN_BINS = ("/usr/sbin/nologin", "/sbin/nologin", "/usr/bin/nologin")
NOLOGIN_SHELLS = frozenset(NOLOGIN_BINS)
GIT_BINS = ("/usr/bin/git", "/bin/git", "/usr/local/bin/git")
SSH_KEYGEN_BINS = ("/usr/bin/ssh-keygen", "/bin/ssh-keygen")
SSH_KEYSCAN_BINS = ("/usr/bin/ssh-keyscan", "/bin/ssh-keyscan")


def system_bin(*candidates):
    for path in candidates:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return candidates[0]


def strip_suffix(value, suffix):
    if suffix and value.endswith(suffix):
        return value[:-len(suffix)]
    return value


def detect_web_identity():
    """Return (web_user, web_group, web_gid) across Debian/Ubuntu, RHEL/Fedora, Arch, and openSUSE."""
    env_user = os.environ.get("HOSTING_WEB_USER", "").strip()
    env_group = os.environ.get("HOSTING_WEB_GROUP", "").strip()
    candidates = []
    if env_user:
        candidates.append((env_user, env_group or env_user))
    try:
        with open("/etc/nginx/nginx.conf", encoding="utf-8") as conf:
            for line in conf:
                match = re.match(r"^\s*user\s+([A-Za-z0-9_.-]+)(?:\s+([A-Za-z0-9_.-]+))?\s*;", line)
                if match:
                    user_name = match.group(1)
                    group_name = match.group(2) or user_name
                    candidates.append((user_name, group_name))
                    break
    except OSError:
        pass
    candidates.extend([
        ("www-data", "www-data"),
        ("nginx", "nginx"),
        ("http", "http"),
        ("wwwrun", "www"),
        ("wwwrun", "wwwrun"),
        ("apache", "apache"),
    ])
    for user_name, group_name in candidates:
        try:
            pw = pwd.getpwnam(user_name)
        except KeyError:
            continue
        try:
            gr = grp.getgrnam(group_name)
            return user_name, gr.gr_name, gr.gr_gid
        except KeyError:
            try:
                gr = grp.getgrgid(pw.pw_gid)
                return user_name, gr.gr_name, gr.gr_gid
            except KeyError:
                continue
    raise ProvisioningError("could not determine Nginx web server user/group on this system")


def uses_nginx_sites_layout():
    return os.path.isdir("/etc/nginx/sites-available") and os.path.isdir("/etc/nginx/sites-enabled")


def nginx_site_paths(filename):
    """Return (config_path, symlink_path_or_None) matching the host distro's Nginx layout."""
    if uses_nginx_sites_layout():
        return (
            f"/etc/nginx/sites-available/{filename}",
            f"/etc/nginx/sites-enabled/{filename}",
        )
    return (f"/etc/nginx/conf.d/{filename}", None)


def nginx_candidate_paths(filename):
    """Return possible (config_path, symlink_path_or_None) tuples for locating existing configs."""
    candidates = []
    if uses_nginx_sites_layout():
        candidates.append((
            f"/etc/nginx/sites-available/{filename}",
            f"/etc/nginx/sites-enabled/{filename}",
        ))
    candidates.append((f"/etc/nginx/conf.d/{filename}", None))
    return candidates


def php_open_basedir(home):
    paths = [home]
    for shared in ("/usr/share/php", "/usr/share/pear"):
        if os.path.isdir(shared):
            paths.append(shared)
    if len(paths) == 1:
        paths.append("/usr/share/php")
    return ":".join(paths)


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


def schedule_php_fpm_reload(php_version=None):
    schedule_php_fpm_reload_version(php_version or PHP_FPM_VERSION)


def sql_string(value):
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def database_sql(statement):
    return run(
        [system_bin(*MARIADB_BINS), "--protocol=socket", "--user=root", "--batch", "--skip-column-names"],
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

    _web_user, _web_group, web_gid = detect_web_identity()
    os.chown(home, account.pw_uid, web_gid)
    os.chmod(home, 0o710)
    os.chown(public_html, account.pw_uid, web_gid)
    os.chmod(public_html, 0o2750)
    setfacl_bin = system_bin(*SETFACL_BINS)
    find_bin = system_bin(*FIND_BINS)
    run([setfacl_bin, "-m", "u:hosting-panel:--x", home])
    run([setfacl_bin, "-m", "u:hosting-panel:rwx,m::rwx", public_html])
    default_acl = f"u::rwx,u:hosting-panel:rwx,u:{username}:rwx,g::r-x,m::rwx,o::---"
    run([find_bin, public_html, "-type", "d", "-exec", setfacl_bin, "-d", "-m", default_acl, "{}", "+"])
    run([setfacl_bin, "-R", "-m", "u:hosting-panel:rwX", public_html])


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
    nginx_available, nginx_enabled = nginx_site_paths(f"hosting-{username}.conf")
    php_runtime = get_php_runtime(PHP_FPM_VERSION) if runtime == "php" else None
    pool_file, fpm_socket = hosting_php_pool_paths(username, php_runtime["version"]) if php_runtime else (None, None)
    _web_user, web_group, _web_gid = detect_web_identity()
    created_paths = []

    if os.path.lexists(nginx_available) or (nginx_enabled and os.path.lexists(nginx_enabled)):
        raise ProvisioningError("website configuration already exists")
    if runtime == "php" and pool_file and os.path.lexists(pool_file):
        raise ProvisioningError("PHP pool configuration already exists")

    if runtime == "php":
        pool = f"""[hosting_{username}]
user = {username}
group = {username}
listen = {fpm_socket}
listen.owner = {username}
listen.group = {web_group}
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
php_admin_value[open_basedir] = {php_open_basedir(home)}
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
            run([php_runtime["binary"], "-t"])
        write_config(nginx_available, vhost)
        created_paths.append(nginx_available)
        if nginx_enabled:
            os.symlink(nginx_available, nginx_enabled)
            created_paths.append(nginx_enabled)
        run([system_bin(*NGINX_BINS), "-t"])
        if pool is not None:
            schedule_php_fpm_reload(php_runtime["version"])
        run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
    except Exception:
        for path in reversed(created_paths):
            try:
                os.unlink(path)
            except FileNotFoundError:
                pass
        try:
            run([system_bin(*NGINX_BINS), "-t"])
            run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
        except Exception:
            pass
        if pool is not None:
            try:
                run([php_runtime["binary"], "-t"])
                schedule_php_fpm_reload(php_runtime["version"])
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
        run([system_bin(*USERADD_BINS), "--no-create-home", "--home-dir", os_home, "--shell", system_bin(*NOLOGIN_BINS), "--user-group", username])
        user_created = True
        account = pwd.getpwnam(username)
        os.mkdir(os_home, 0o750)
        _web_user, _web_group, web_gid = detect_web_identity()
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
                nginx_available, nginx_enabled = nginx_site_paths(f"hosting-{username}.conf")
                pool_file, _sock = hosting_php_pool_paths(username, PHP_FPM_VERSION) if runtime == "php" else (None, None)
                for path in (nginx_enabled, nginx_available, pool_file):
                    if not path:
                        continue
                    try:
                        os.unlink(path)
                    except FileNotFoundError:
                        pass
                run([system_bin(*NGINX_BINS), "-t"])
                run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
                if runtime == "php":
                    php_rt = get_php_runtime(PHP_FPM_VERSION)
                    run([php_rt["binary"], "-t"])
                    schedule_php_fpm_reload(php_rt["version"])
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
                run([system_bin(*USERDEL_BINS), username])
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
        if (existing_account.pw_dir != os_home or existing_account.pw_shell not in NOLOGIN_SHELLS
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
            os.chown(public_html_path(username), existing_account.pw_uid, detect_web_identity()[2])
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
        run([system_bin(*USERADD_BINS), "--no-create-home", "--home-dir", os_home, "--shell", system_bin(*NOLOGIN_BINS), "--user-group", username])
        user_created = True
        account = pwd.getpwnam(username)
        _web_user, _web_group, web_gid = detect_web_identity()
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
                run([system_bin(*USERDEL_BINS), username])
            except Exception:
                pass
        if os.path.isdir(home) and not os.path.islink(home):
            shutil.rmtree(home, ignore_errors=True)
        if os.path.isdir(os_home) and not os.path.islink(os_home):
            shutil.rmtree(os_home, ignore_errors=True)
        raise


def installed_php_runtimes():
    """Detect installed PHP-FPM runtimes across Debian/Ubuntu, RHEL/Fedora (Remi + default), Arch, and openSUSE."""
    runtimes = {}

    # 1. Debian / Ubuntu multi-version layout (/etc/php/<ver>/fpm/pool.d + /usr/sbin/php-fpm<ver>)
    php_dir = "/etc/php"
    if os.path.isdir(php_dir):
        for entry in sorted(os.listdir(php_dir)):
            if re.fullmatch(r"\d+\.\d+", entry):
                binary = f"/usr/sbin/php-fpm{entry}"
                pool_dir = f"/etc/php/{entry}/fpm/pool.d"
                if os.path.isfile(binary) and os.access(binary, os.X_OK) and os.path.isdir(pool_dir):
                    runtimes[entry] = {
                        "version": entry,
                        "binary": binary,
                        "pool_dir": pool_dir,
                        "service": f"php{entry}-fpm",
                        "socket_dir": "/run/php",
                    }

    # 2. RHEL / Rocky / Alma / Fedora Remi SCL multi-version layout (/etc/opt/remi/php<XY>/php-fpm.d)
    remi_root = "/etc/opt/remi"
    if os.path.isdir(remi_root):
        for slug in sorted(os.listdir(remi_root)):
            match = re.fullmatch(r"php(\d)(\d+)", slug)
            if not match:
                continue
            ver = f"{match.group(1)}.{match.group(2)}"
            binary = f"/opt/remi/{slug}/root/usr/sbin/php-fpm"
            pool_dir = f"/etc/opt/remi/{slug}/php-fpm.d"
            if ver not in runtimes and os.path.isfile(binary) and os.access(binary, os.X_OK) and os.path.isdir(pool_dir):
                remi_run = f"/var/opt/remi/{slug}/run/php-fpm"
                socket_dir = remi_run if os.path.isdir(remi_run) else "/run/php-fpm"
                runtimes[ver] = {
                    "version": ver,
                    "binary": binary,
                    "pool_dir": pool_dir,
                    "service": f"{slug}-php-fpm",
                    "socket_dir": socket_dir,
                }

    # 3. Single-version distro layout (RHEL/Fedora default, Arch Linux, openSUSE)
    for binary in ("/usr/sbin/php-fpm", "/usr/bin/php-fpm"):
        if not (os.path.isfile(binary) and os.access(binary, os.X_OK)):
            continue
        try:
            out = run([binary, "-v"])
        except ProvisioningError:
            continue
        match = re.search(r"PHP\s+(\d+\.\d+)\.\d+", out)
        if not match:
            continue
        ver = match.group(1)
        if ver in runtimes:
            continue
        pool_dir = next(
            (d for d in ("/etc/php-fpm.d", "/etc/php/php-fpm.d", "/etc/php8/fpm/php-fpm.d", "/etc/php/fpm/pool.d") if os.path.isdir(d)),
            "/etc/php-fpm.d",
        )
        socket_dir = next(
            (d for d in ("/run/php-fpm", "/run/php") if os.path.isdir(d)),
            "/run/php-fpm",
        )
        runtimes[ver] = {
            "version": ver,
            "binary": binary,
            "pool_dir": pool_dir,
            "service": "php-fpm",
            "socket_dir": socket_dir,
        }

    return runtimes


def get_php_runtime(php_version=None):
    runtimes = installed_php_runtimes()
    if php_version and php_version in runtimes:
        return runtimes[php_version]
    if not php_version and PHP_FPM_VERSION in runtimes:
        return runtimes[PHP_FPM_VERSION]
    if runtimes and not php_version:
        default_ver = sorted(runtimes.keys(), key=lambda v: [int(x) for x in v.split(".")])[-1]
        return runtimes[default_ver]
    ver = php_version or PHP_FPM_VERSION
    return {
        "version": ver,
        "binary": f"/usr/sbin/php-fpm{ver}",
        "pool_dir": f"/etc/php/{ver}/fpm/pool.d",
        "service": f"php{ver}-fpm",
        "socket_dir": "/run/php",
    }


def hosting_php_pool_paths(username, php_version=None):
    runtime = get_php_runtime(php_version)
    version = runtime["version"]
    pool_file = os.path.join(runtime["pool_dir"], f"hosting-{username}.conf")
    fpm_socket = os.path.join(runtime["socket_dir"], f"php{version}-fpm-{username}.sock")
    return pool_file, fpm_socket


def installed_php_versions():
    return {ver: meta["binary"] for ver, meta in installed_php_runtimes().items()}


def installed_node_versions():
    candidates = ["/usr/bin/node", "/usr/local/bin/node"]
    for base in ("/opt", "/usr/local"):
        if os.path.isdir(base):
            for entry in sorted(os.listdir(base)):
                if entry.startswith("node-"):
                    candidates.append(os.path.join(base, entry, "bin", "node"))
    versions = {}
    for binary in candidates:
        if not (os.path.isfile(binary) and os.access(binary, os.X_OK)):
            continue
        try:
            out = run([binary, "-v"])
        except ProvisioningError:
            continue
        match = re.match(r"^v(\d+)\.\d+\.\d+", out.strip())
        if match and match.group(1) not in versions:
            versions[match.group(1)] = binary
    return versions


def resolve_runtime_version(runtime, requested):
    if runtime == "static":
        return None, None
    if runtime == "php":
        available = installed_php_versions()
        if not available:
            raise ProvisioningError("no PHP-FPM version is installed on this server")
        if requested:
            if requested not in available:
                raise ProvisioningError(f"PHP version {requested} is not installed")
            return requested, available[requested]
        default_ver = PHP_FPM_VERSION if PHP_FPM_VERSION in available else sorted(available.keys())[-1]
        return default_ver, available[default_ver]
    if runtime == "node":
        available = installed_node_versions()
        if not available:
            raise ProvisioningError("no Node.js runtime is installed on this server")
        if requested:
            if requested not in available:
                raise ProvisioningError(f"Node.js version {requested} is not installed")
            return requested, available[requested]
        default_ver = sorted(available.keys(), key=int)[-1]
        return default_ver, available[default_ver]
    raise ProvisioningError("invalid runtime")


def schedule_php_fpm_reload_version(php_version=None):
    runtime = get_php_runtime(php_version)
    unit_name = f"hosting-fpm-reload-{secrets.token_hex(6)}"
    run([
        system_bin(*SYSTEMD_RUN_BINS),
        "--quiet",
        "--collect",
        f"--unit={unit_name}",
        "--on-active=3s",
        system_bin(*SYSTEMCTL_BINS),
        "reload",
        runtime["service"],
    ])


def create_user_php_pool(username, account, php_version=None):
    runtime = get_php_runtime(php_version)
    pool_file, fpm_socket = hosting_php_pool_paths(username, runtime["version"])
    if os.path.lexists(pool_file):
        if os.path.islink(pool_file) or not os.path.isfile(pool_file):
            raise ProvisioningError("PHP-FPM pool path is not a regular file")
        return pool_file, fpm_socket, False

    os.makedirs(runtime["socket_dir"], mode=0o755, exist_ok=True)
    _web_user, web_group, _web_gid = detect_web_identity()
    home = os_home_path(username)
    pool = f"""[hosting_{username}]
user = {username}
group = {username}
listen = {fpm_socket}
listen.owner = {username}
listen.group = {web_group}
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
php_admin_value[open_basedir] = {php_open_basedir(home)}
php_admin_value[session.save_path] = {home}/tmp
php_admin_value[upload_tmp_dir] = {home}/tmp
php_admin_value[sys_temp_dir] = {home}/tmp
"""
    write_config(pool_file, pool)
    return pool_file, fpm_socket, True


def node_service_name(domain_id):
    return f"hosting-node-{domain_id}.service"


def node_service_path(domain_id):
    return f"/etc/systemd/system/{node_service_name(domain_id)}"


def allocate_node_port(preferred_port=None):
    used_ports = set()
    systemd_dir = "/etc/systemd/system"
    if os.path.isdir(systemd_dir):
        for entry in os.listdir(systemd_dir):
            if entry.startswith("hosting-node-") and entry.endswith(".service"):
                try:
                    with open(os.path.join(systemd_dir, entry), encoding="utf-8") as unit_file:
                        for line in unit_file:
                            m = re.match(r"^Environment=PORT=(\d+)\s*$", line.strip())
                            if m:
                                used_ports.add(int(m.group(1)))
                except OSError:
                    pass

    def port_available(candidate):
        if candidate < 31000 or candidate > 39999 or candidate in used_ports:
            return False
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(("127.0.0.1", candidate))
            return True
        except OSError:
            return False
        finally:
            probe.close()

    if isinstance(preferred_port, int) and 31000 <= preferred_port <= 39999:
        return preferred_port

    for candidate in range(31000, 40000):
        if port_available(candidate):
            return candidate
    raise ProvisioningError("no free local port available for Node.js application")


def ensure_node_starter_file(username, account, document_root, domain):
    if next(os.scandir(document_root), None) is not None:
        return
    starter_path = os.path.join(document_root, "server.js")
    starter_content = f"""const http = require('http');

const port = Number(process.env.PORT || 3000);
const host = process.env.HOST || '127.0.0.1';

const server = http.createServer((req, res) => {{
  res.writeHead(200, {{ 'Content-Type': 'text/html; charset=utf-8' }});
  res.end(`<!doctype html>
<html lang="id">
<head><meta charset="utf-8"><title>{domain} — Node.js Aktif</title>
<style>body{{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;display:grid;place-items:center;min-height:100vh;margin:0}}.card{{max-width:480px;padding:2rem;border-radius:1rem;background:#1e293b;border:1px solid #334155;box-shadow:0 20px 50px rgba(0,0,0,.35)}}code{{background:#0f172a;padding:.2rem .45rem;border-radius:.4rem;color:#38bdf8}}</style></head>
<body><div class="card"><h1>Node.js Siap Digunakan</h1><p>Domain <strong>{domain}</strong> berjalan dengan Node.js <code>${{process.version}}</code> pada port internal <code>${{port}}</code>.</p><p>Unggah aplikasi Anda atau ubah <code>server.js</code> / <code>package.json</code> melalui File Manager atau GitHub, lalu klik <strong>Restart App</strong>.</p></div></body></html>`);
}});

server.listen(port, host, () => {{
  console.log(`Server listening on http://${{host}}:${{port}}`);
}});
"""
    write_config(starter_path, starter_content)
    _web_user, _web_group, web_gid = detect_web_identity()
    os.chown(starter_path, account.pw_uid, web_gid)
    os.chmod(starter_path, 0o660)


def configure_node_service(username, account, domain_id, domain, document_root, node_binary, port):
    runner = "/usr/local/libexec/hosting-node-runner.sh"
    if not (os.path.isfile(runner) and os.access(runner, os.X_OK)):
        raise ProvisioningError("Node.js runner script is not installed at /usr/local/libexec/hosting-node-runner.sh")
    ensure_node_starter_file(username, account, document_root, domain)
    unit_file = node_service_path(domain_id)
    home = os_home_path(username)
    node_bin_dir = os.path.dirname(node_binary)
    unit = f"""[Unit]
Description=Hosting Node.js App ({domain})
After=network.target

[Service]
Type=simple
User={username}
Group={username}
WorkingDirectory={document_root}
Environment=HOME={home}
Environment=NODE_ENV=production
Environment=HOST=127.0.0.1
Environment=PORT={port}
Environment=NODE_BIN={node_binary}
Environment=PATH={node_bin_dir}:/usr/local/bin:/usr/bin:/bin
ExecStart={runner}
Restart=on-failure
RestartSec=5
MemoryMax=512M
TasksMax=256
CPUQuota=80%
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
"""
    write_config(unit_file, unit)
    os.chmod(unit_file, 0o644)
    systemctl_bin = system_bin(*SYSTEMCTL_BINS)
    run([systemctl_bin, "daemon-reload"])
    run([systemctl_bin, "enable", "--now", node_service_name(domain_id)])
    run([systemctl_bin, "restart", node_service_name(domain_id)])


def remove_node_service(domain_id):
    unit_file = node_service_path(domain_id)
    service = node_service_name(domain_id)
    changed = False
    if os.path.lexists(unit_file):
        systemctl_bin = system_bin(*SYSTEMCTL_BINS)
        try:
            run([systemctl_bin, "disable", "--now", service])
        except ProvisioningError:
            pass
        remove_managed_config(unit_file)
        run([systemctl_bin, "daemon-reload"])
        changed = True
    return changed


def build_domain_vhost(username, domain, document_root, runtime, fpm_socket=None, node_port=None):
    header = f"# hosting-user: {username}\n# hosting-root: {document_root}\n# hosting-runtime: {runtime}\n"
    if runtime == "node":
        return header + f"""server {{
    listen 127.0.0.1:8000;
    server_name {domain};
    server_tokens off;

    location / {{
        proxy_pass http://127.0.0.1:{node_port};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 60s;
    }}
}}
"""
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

    return header + f"""server {{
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
    if runtime not in {"static", "php", "node"}:
        raise ProvisioningError("invalid runtime")
    requested_version = payload.get("runtime_version")
    if requested_version is not None and (not isinstance(requested_version, str) or len(requested_version) > 24):
        raise ProvisioningError("invalid runtime version")
    runtime_version, runtime_binary = resolve_runtime_version(runtime, requested_version)
    return username, domain_id, subdomain, root_domain.lower(), relative_root, runtime, runtime_version, runtime_binary


def create_domain(payload):
    username, domain_id, subdomain, root_domain, relative_root, runtime, runtime_version, runtime_binary = validate_domain_payload(payload)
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
    if (account.pw_dir != home or account.pw_shell not in NOLOGIN_SHELLS
            or account.pw_gid != private_group.gr_gid):
        raise ProvisioningError("Linux account is not a managed hosting user")
    for directory in (home, public_html, hosting_home):
        if os.path.islink(directory) or not os.path.isdir(directory) or os.stat(directory).st_uid != account.pw_uid:
            raise ProvisioningError("hosting directory is missing or unsafe")

    domain = f"{subdomain}.{root_domain}"
    document_root = os.path.join(public_html, *relative_root.split("/"))
    created_directories = []
    current_path = public_html
    _web_user, _web_group, web_gid = detect_web_identity()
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

    nginx_available, nginx_enabled = nginx_site_paths(f"{domain}.conf")
    if os.path.lexists(nginx_available) or (nginx_enabled and os.path.lexists(nginx_enabled)):
        for path in reversed(created_directories):
            try:
                os.rmdir(path)
            except OSError:
                pass
        raise ProvisioningError("domain configuration already exists")

    pool_file = None
    fpm_socket = None
    pool_created = False
    node_port = None
    node_service_created = False
    config_created = False
    enabled_created = False

    try:
        if runtime == "php":
            pool_file, fpm_socket, pool_created = create_user_php_pool(username, account, runtime_version)
        elif runtime == "node":
            node_port = allocate_node_port()
            configure_node_service(username, account, domain_id, domain, document_root, runtime_binary, node_port)
            node_service_created = True

        vhost = build_domain_vhost(username, domain, document_root, runtime, fpm_socket=fpm_socket, node_port=node_port)
        write_config(nginx_available, vhost)
        config_created = True
        if nginx_enabled:
            os.symlink(nginx_available, nginx_enabled)
            enabled_created = True
        if pool_created:
            run([get_php_runtime(runtime_version)["binary"], "-t"])
        run([system_bin(*NGINX_BINS), "-t"])
        if pool_created:
            schedule_php_fpm_reload_version(runtime_version)
        run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
    except Exception:
        if enabled_created and nginx_enabled:
            try:
                os.unlink(nginx_enabled)
            except FileNotFoundError:
                pass
        if config_created:
            try:
                os.unlink(nginx_available)
            except FileNotFoundError:
                pass
        if node_service_created:
            try:
                remove_node_service(domain_id)
            except Exception:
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
        "runtime_version": runtime_version,
        "node_port": node_port,
        "status": "active",
    }


def delete_domain(payload):
    username = validate_os_username(payload)
    domain_id = payload.get("domain_id")
    if type(domain_id) is not int or domain_id < 1:
        raise ProvisioningError("invalid domain id")
    domain = validate_hosting_domain(payload.get("domain")) if payload.get("domain") is not None else None
    changed = remove_managed_domain_config(username, domain_id, domain)
    remove_node_service(domain_id)
    if changed:
        run([system_bin(*NGINX_BINS), "-t"])
        run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
    return {"ok": True, "username": username, "domain_id": domain_id, "status": "disabled"}


def restart_domain(payload):
    username = validate_os_username(payload)
    domain_id = payload.get("domain_id")
    if type(domain_id) is not int or domain_id < 1:
        raise ProvisioningError("invalid domain id")
    unit_file = node_service_path(domain_id)
    if not os.path.isfile(unit_file) or os.path.islink(unit_file):
        raise ProvisioningError("Node.js service for this domain does not exist")
    with open(unit_file, encoding="utf-8") as f:
        unit_content = f.read()
    if f"User={username}\n" not in unit_content:
        raise ProvisioningError("Node.js service does not belong to this hosting user")
    run([system_bin(*SYSTEMCTL_BINS), "restart", node_service_name(domain_id)])
    return {"ok": True, "domain_id": domain_id, "status": "restarted"}


def is_local_port_open(port):
    if not isinstance(port, int) or port < 1 or port > 65535:
        return False
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.4)
    try:
        return sock.connect_ex(("127.0.0.1", port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def restart_domain_stream(conn, payload):
    username = validate_os_username(payload)
    domain_id = payload.get("domain_id")
    if type(domain_id) is not int or domain_id < 1:
        raise ProvisioningError("invalid domain id")
    unit_file = node_service_path(domain_id)
    if not os.path.isfile(unit_file) or os.path.islink(unit_file):
        raise ProvisioningError("Node.js service for this domain does not exist")
    with open(unit_file, encoding="utf-8") as f:
        unit_content = f.read()
    if f"User={username}\n" not in unit_content:
        raise ProvisioningError("Node.js service does not belong to this hosting user")

    port = payload.get("node_port")
    if not isinstance(port, int):
        m = re.search(r"^Environment=PORT=(\d+)\s*$", unit_content, re.MULTILINE)
        port = int(m.group(1)) if m else None

    service = node_service_name(domain_id)

    def send_event(obj):
        conn.sendall(json.dumps(obj, separators=(",", ":")).encode("utf-8") + b"\n")

    send_event({"type": "status", "state": "restarting", "message": f"Menghentikan dan memulai ulang {service}..."})
    send_event({"type": "chunk", "data": f"==> Restarting {service} (target port: {port or '-'})\n"})

    # Start journalctl -f before triggering restart so we capture every single startup line in real time
    systemctl_bin = system_bin(*SYSTEMCTL_BINS)
    journal_proc = subprocess.Popen(
        [system_bin(*JOURNALCTL_BINS), "-u", service, "-f", "-n", "0", "--no-pager", "-o", "short-iso"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
    )
    jfd = journal_proc.stdout.fileno()
    started = time.monotonic()
    client_gone = False
    port_open = False
    active_state = "unknown"
    sub_state = "unknown"
    restarts_before = 0
    try:
        n_str = run([systemctl_bin, "show", "-p", "NRestarts", "--value", service])
        restarts_before = int(n_str) if n_str.isdigit() else 0
    except ProvisioningError:
        pass

    try:
        try:
            run([systemctl_bin, "restart", service])
        except ProvisioningError as error:
            send_event({"type": "chunk", "data": f"[ERROR] {error}\n"})

        # Watch live journal logs & check service/port health for up to 12 seconds
        max_watch = 12.0
        settle_until = None
        failed_detected = False

        while True:
            elapsed = time.monotonic() - started
            if elapsed >= max_watch:
                break
            if settle_until is not None and time.monotonic() >= settle_until:
                break

            ready, _, _ = select.select([jfd], [], [], 0.35)
            if ready:
                raw_bytes = os.read(jfd, 4096)
                if raw_bytes:
                    text = raw_bytes.decode("utf-8", errors="replace")
                    try:
                        send_event({"type": "chunk", "data": text})
                    except OSError:
                        client_gone = True
                        break

            # Poll systemd status & local TCP port
            try:
                props = run([
                    systemctl_bin, "show",
                    "-p", "ActiveState", "-p", "SubState", "-p", "NRestarts", "-p", "Result",
                    service,
                ])
                kv = dict(line.split("=", 1) for line in props.splitlines() if "=" in line)
                active_state = kv.get("ActiveState", "unknown")
                sub_state = kv.get("SubState", "unknown")
                n_restarts = int(kv.get("NRestarts", "0")) if kv.get("NRestarts", "0").isdigit() else 0
                result_state = kv.get("Result", "")
            except ProvisioningError:
                n_restarts = restarts_before
                result_state = ""

            if port and is_local_port_open(port) and active_state == "active":
                if not port_open:
                    port_open = True
                    try:
                        send_event({
                            "type": "status",
                            "state": "running",
                            "message": f"Aplikasi aktif dan port {port} berhasil terbuka (LISTEN).",
                        })
                    except OSError:
                        client_gone = True
                        break
                    settle_until = min(time.monotonic() + 1.5, started + max_watch)
            elif (active_state == "failed" or sub_state == "auto-restart"
                    or (result_state not in {"", "success"} and elapsed > 1.0)
                    or n_restarts > restarts_before):
                if not failed_detected:
                    failed_detected = True
                    try:
                        send_event({
                            "type": "status",
                            "state": "failed",
                            "message": f"Aplikasi gagal berjalan ({active_state}/{sub_state}). Periksa log di bawah.",
                        })
                    except OSError:
                        client_gone = True
                        break
                    settle_until = min(time.monotonic() + 1.5, started + max_watch)
    finally:
        try:
            journal_proc.terminate()
            journal_proc.wait(timeout=2)
        except Exception:
            try:
                journal_proc.kill()
            except Exception:
                pass
        try:
            journal_proc.stdout.close()
        except Exception:
            pass

    if client_gone:
        return

    # Final check (always re-verify port in case the app bound briefly and then crashed)
    port_open = is_local_port_open(port) if port else False
    success = (active_state == "active" and (port is None or port_open))
    send_event({
        "type": "done",
        "ok": success,
        "active_state": active_state,
        "sub_state": sub_state,
        "port": port,
        "port_open": port_open,
        "duration_ms": int((time.monotonic() - started) * 1000),
        "message": (
            f"Service aktif dan mendengarkan pada port {port}."
            if success
            else f"Service belum siap ({active_state}/{sub_state}, port {port}: {'LISTEN' if port_open else 'belum terbuka'}). Periksa log error di atas."
        ),
    })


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
    runtime = payload.get("runtime", "php")
    if runtime not in {"php", "node", "static"}:
        raise ProvisioningError("invalid runtime")
    requested_version = payload.get("runtime_version")
    runtime_version, runtime_binary = resolve_runtime_version(runtime, requested_version)

    try:
        account = pwd.getpwnam(username)
        private_group = grp.getgrnam(username)
    except KeyError as error:
        raise ProvisioningError("hosting Linux account does not exist") from error
    public_html = public_html_path(username)
    if (account.pw_dir != os_home_path(username) or account.pw_shell not in NOLOGIN_SHELLS
            or account.pw_gid != private_group.gr_gid or os.path.islink(public_html)
            or not os.path.isdir(public_html) or os.stat(public_html).st_uid != account.pw_uid):
        raise ProvisioningError("hosting document root is missing or unsafe")

    config_paths = (
        nginx_candidate_paths(f"{domain}.conf")
        + nginx_candidate_paths(f"hosting-domain-{domain_id}.conf")
    )
    existing_configs = [
        (available, enabled)
        for available, enabled in config_paths
        if os.path.lexists(available) or (enabled and os.path.lexists(enabled))
    ]
    if len(existing_configs) != 1:
        raise ProvisioningError("domain configuration is missing or ambiguous")
    available, enabled = existing_configs[0]
    if os.path.islink(available) or not os.path.isfile(available):
        raise ProvisioningError("domain configuration path is unsafe")
    if enabled is not None and (not os.path.islink(enabled) or os.path.realpath(enabled) != os.path.realpath(available)):
        raise ProvisioningError("domain configuration path is unsafe")

    try:
        with open(available, encoding="utf-8") as config_file:
            previous_config = config_file.read()
    except OSError as error:
        raise ProvisioningError("could not inspect domain configuration") from error
    server_names = [line.strip()[12:].rstrip(";").strip() for line in previous_config.splitlines() if line.strip().startswith("server_name ")]
    root_lines = [line.strip()[5:].rstrip(";").strip() for line in previous_config.splitlines() if line.strip().startswith("root ")]
    user_markers = [line.strip().split(":", 1)[1].strip() for line in previous_config.splitlines() if line.strip().startswith("# hosting-user:")]
    public_prefix = public_html + "/"
    owns_by_root = len(root_lines) == 1 and root_lines[0].startswith(public_prefix)
    owns_by_marker = len(user_markers) == 1 and user_markers[0] == username
    if len(server_names) != 1 or server_names[0] != domain or not (owns_by_root or owns_by_marker):
        raise ProvisioningError("domain configuration does not belong to this user")

    target_root = os.path.join(public_html, *relative_root.split("/"))
    created_directories = []
    current_path = public_html
    _web_user, _web_group, web_gid = detect_web_identity()
    pool_file = None
    fpm_socket = None
    pool_created = False
    node_port = None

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

        if runtime == "php":
            remove_node_service(domain_id)
            pool_file, fpm_socket, pool_created = create_user_php_pool(username, account, runtime_version)
        elif runtime == "node":
            preferred = payload.get("node_port")
            node_port = allocate_node_port(preferred if isinstance(preferred, int) else None)
            configure_node_service(username, account, domain_id, domain, target_root, runtime_binary, node_port)
        else:
            remove_node_service(domain_id)

        new_config = build_domain_vhost(username, domain, target_root, runtime, fpm_socket=fpm_socket, node_port=node_port)
        write_config(available, new_config)
        try:
            if pool_created:
                run([get_php_runtime(runtime_version)["binary"], "-t"])
            run([system_bin(*NGINX_BINS), "-t"])
            if pool_created:
                schedule_php_fpm_reload_version(runtime_version)
            run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
        except Exception:
            write_config(available, previous_config)
            try:
                run([system_bin(*NGINX_BINS), "-t"])
                run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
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

    return {
        "ok": True,
        "domain_id": domain_id,
        "domain": domain,
        "document_root": target_root,
        "runtime": runtime,
        "runtime_version": runtime_version,
        "node_port": node_port,
        "status": "updated",
    }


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


def user_ssh_paths(username):
    home = os_home_path(username)
    ssh_dir = os.path.join(home, ".ssh")
    private_key = os.path.join(ssh_dir, "id_ed25519")
    public_key = os.path.join(ssh_dir, "id_ed25519.pub")
    known_hosts = os.path.join(ssh_dir, "known_hosts")
    return ssh_dir, private_key, public_key, known_hosts


def ensure_user_ssh_dir(username):
    account, _home, _pub, _target, _rel = resolve_user_public_dir(username, "")
    ssh_dir, private_key, public_key, known_hosts = user_ssh_paths(username)
    if os.path.islink(ssh_dir):
        raise ProvisioningError("SSH directory cannot be a symbolic link")
    if not os.path.isdir(ssh_dir):
        os.mkdir(ssh_dir, 0o700)
    os.chown(ssh_dir, account.pw_uid, account.pw_gid)
    os.chmod(ssh_dir, 0o700)
    return account, ssh_dir, private_key, public_key, known_hosts


def ensure_github_known_hosts(account, known_hosts):
    if os.path.islink(known_hosts):
        raise ProvisioningError("known_hosts cannot be a symbolic link")
    if os.path.isfile(known_hosts):
        try:
            with open(known_hosts, encoding="utf-8") as kh:
                if "github.com" in kh.read():
                    return
        except OSError:
            pass
    try:
        scanned = run([system_bin(*SSH_KEYSCAN_BINS), "-t", "ed25519,rsa,ecdsa", "github.com"])
        if scanned.strip():
            write_config(known_hosts, scanned.strip() + "\n")
            os.chown(known_hosts, account.pw_uid, account.pw_gid)
            os.chmod(known_hosts, 0o644)
    except ProvisioningError:
        pass


def ssh_key_fingerprint(public_key_path):
    if not os.path.isfile(public_key_path) or os.path.islink(public_key_path):
        return ""
    try:
        out = run([system_bin(*SSH_KEYGEN_BINS), "-lf", public_key_path])
        parts = out.split()
        return parts[1] if len(parts) >= 2 else out
    except ProvisioningError:
        return ""


def github_get_ssh_key(payload):
    username = validate_os_username(payload)
    _ssh_dir, private_key, public_key, _known_hosts = user_ssh_paths(username)
    has_private = os.path.isfile(private_key) and not os.path.islink(private_key)
    pub_content = ""
    if os.path.isfile(public_key) and not os.path.islink(public_key):
        try:
            with open(public_key, encoding="utf-8") as pub_file:
                pub_content = pub_file.read().strip()
        except OSError:
            pub_content = ""
    return {
        "ok": True,
        "has_key": has_private,
        "public_key": pub_content,
        "fingerprint": ssh_key_fingerprint(public_key) if pub_content else "",
    }


def github_save_ssh_key(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    private_key_text = payload.get("private_key")
    public_key_text = payload.get("public_key") or ""
    if not isinstance(private_key_text, str) or len(private_key_text) > 16384 or "\x00" in private_key_text:
        raise ProvisioningError("SSH private key tidak valid")
    private_key_clean = private_key_text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"
    if not (private_key_clean.startswith("-----BEGIN ") and "PRIVATE KEY-----" in private_key_clean):
        raise ProvisioningError("Format SSH private key tidak dikenali (harus diawali -----BEGIN ... PRIVATE KEY-----)")

    if not isinstance(public_key_text, str) or len(public_key_text) > 4096 or "\x00" in public_key_text:
        raise ProvisioningError("SSH public key tidak valid")
    public_key_clean = public_key_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if public_key_clean:
        if "\n" in public_key_clean or not re.match(r"^(ssh-(ed25519|rsa|dss)|ecdsa-sha2-nistp\d+|sk-ssh-\S+)\s+[A-Za-z0-9+/=]+", public_key_clean):
            raise ProvisioningError("Format SSH public key tidak valid (contoh: ssh-ed25519 AAAA...)")

    account, _ssh_dir, private_path, public_path, known_hosts = ensure_user_ssh_dir(username)
    for path in (private_path, public_path):
        if os.path.islink(path):
            raise ProvisioningError("SSH key path cannot be a symbolic link")

    temp_priv = private_path + ".validate"
    write_config(temp_priv, private_key_clean)
    os.chmod(temp_priv, 0o600)
    try:
        derived_pub = run([system_bin(*SSH_KEYGEN_BINS), "-y", "-P", "", "-f", temp_priv]).strip()
    except ProvisioningError as error:
        try:
            os.unlink(temp_priv)
        except FileNotFoundError:
            pass
        raise ProvisioningError("Private key tidak valid atau masih memakai passphrase (gunakan key tanpa passphrase)") from error

    final_pub = public_key_clean if public_key_clean else derived_pub
    os.replace(temp_priv, private_path)
    os.chown(private_path, account.pw_uid, account.pw_gid)
    os.chmod(private_path, 0o600)

    write_config(public_path, final_pub + "\n")
    os.chown(public_path, account.pw_uid, account.pw_gid)
    os.chmod(public_path, 0o644)

    ensure_github_known_hosts(account, known_hosts)
    return {
        "ok": True,
        "has_key": True,
        "public_key": final_pub,
        "fingerprint": ssh_key_fingerprint(public_path),
    }


def github_generate_ssh_key(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    account, _ssh_dir, private_path, public_path, known_hosts = ensure_user_ssh_dir(username)
    for path in (private_path, public_path):
        if os.path.islink(path):
            raise ProvisioningError("SSH key path cannot be a symbolic link")
        if os.path.exists(path):
            os.unlink(path)

    run([system_bin(*SSH_KEYGEN_BINS), "-t", "ed25519", "-N", "", "-C", f"{username}@{HOSTING_DOMAIN}", "-f", private_path])
    os.chown(private_path, account.pw_uid, account.pw_gid)
    os.chmod(private_path, 0o600)
    os.chown(public_path, account.pw_uid, account.pw_gid)
    os.chmod(public_path, 0o644)
    ensure_github_known_hosts(account, known_hosts)

    with open(public_path, encoding="utf-8") as pub_file:
        pub_content = pub_file.read().strip()
    return {
        "ok": True,
        "has_key": True,
        "public_key": pub_content,
        "fingerprint": ssh_key_fingerprint(public_path),
    }


def github_delete_ssh_key(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    _ssh_dir, private_path, public_path, _known_hosts = user_ssh_paths(username)
    for path in (private_path, public_path):
        remove_managed_config(path)
    return {"ok": True, "has_key": False}


def validate_github_repository_payload(payload):
    username = validate_os_username(payload)
    repository_url = payload.get("repository_url")
    if not isinstance(repository_url, str):
        raise ProvisioningError("GitHub repository URL is invalid")
    raw_url = repository_url.strip()
    https_match = re.fullmatch(
        r"https://github\.com/([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,100})(?:\.git)?/?",
        raw_url,
        re.IGNORECASE,
    )
    ssh_match = re.fullmatch(
        r"(?:git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9-]{1,39})/([A-Za-z0-9_.-]{1,100})(?:\.git)?",
        raw_url,
        re.IGNORECASE,
    )
    if https_match and https_match.group(2) not in {".", ".."}:
        repository_url = f"https://github.com/{https_match.group(1)}/{strip_suffix(https_match.group(2), '.git')}.git"
    elif ssh_match and ssh_match.group(2) not in {".", ".."}:
        repository_url = f"git@github.com:{ssh_match.group(1)}/{strip_suffix(ssh_match.group(2), '.git')}.git"
    else:
        raise ProvisioningError("Gunakan URL GitHub HTTPS (https://github.com/owner/repo) atau SSH (git@github.com:owner/repo.git)")

    branch = payload.get("branch")
    if (not isinstance(branch, str) or len(branch) > 100
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,99}", branch)
            or ".." in branch or "//" in branch or branch.endswith("/") or "@{" in branch):
        raise ProvisioningError("Git branch is invalid")
    run([system_bin(*GIT_BINS), "check-ref-format", "--branch", branch])

    relative_root = payload.get("document_root")
    if (not isinstance(relative_root, str) or len(relative_root) > 180
            or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", relative_root)):
        raise ProvisioningError("repository folder must be inside public_html")
    return username, repository_url, branch, relative_root


def run_as_hosting_user(username, args, timeout=300, use_ssh=False):
    account = pwd.getpwnam(username)
    extra_env = []
    if use_ssh:
        _ssh_dir, private_path, _public_path, known_hosts = user_ssh_paths(username)
        if not os.path.isfile(private_path) or os.path.islink(private_path):
            raise ProvisioningError("SSH private key belum dikonfigurasi. Simpan atau generate SSH key di halaman GitHub terlebih dahulu.")
        ensure_github_known_hosts(account, known_hosts)
        ssh_cmd = (
            f"ssh -i {shlex.quote(private_path)} "
            "-o IdentitiesOnly=yes -o BatchMode=yes "
            f"-o UserKnownHostsFile={shlex.quote(known_hosts)} "
            "-o StrictHostKeyChecking=accept-new"
        )
        extra_env.extend(["-E", f"GIT_SSH_COMMAND={ssh_cmd}"])

    unit_name = f"hosting-git-{username}-{secrets.token_hex(6)}"
    cmd = [
        system_bin(*SYSTEMD_RUN_BINS),
        "--quiet",
        "--pipe",
        "--wait",
        "--collect",
        f"--unit={unit_name}",
        f"--uid={username}",
        f"--gid={username}",
        "-p", "MemoryMax=512M",
        "-p", "TasksMax=96",
        "-p", "NoNewPrivileges=true",
        "-p", "PrivateTmp=true",
        "-p", f"RuntimeMaxSec={timeout}",
        "-E", f"HOME={account.pw_dir}",
        "-E", f"USER={username}",
        "-E", f"LOGNAME={username}",
        "-E", "PATH=/usr/local/bin:/usr/bin:/bin",
        "-E", "LANG=C.UTF-8",
        "-E", "GIT_TERMINAL_PROMPT=0",
        "-E", "GIT_CONFIG_NOSYSTEM=1",
        *extra_env,
        "--",
        *args,
    ]
    result = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout + 15,
        check=False,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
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
    if (account.pw_dir != os_home_path(username) or account.pw_shell not in NOLOGIN_SHELLS
            or account.pw_gid != private_group.gr_gid or os.path.islink(public_html)
            or not os.path.isdir(public_html) or os.stat(public_html).st_uid != account.pw_uid):
        raise ProvisioningError("hosting public directory is missing or unsafe")

    current_path = public_html
    segments = relative_root.split("/")
    web_user, _web_group, web_gid = detect_web_identity()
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
        run([system_bin(*SETFACL_BINS), "-m", f"u:{web_user}:--x", current_path])

    target = os.path.join(public_html, *segments)
    if os.path.commonpath([public_html, target]) != public_html:
        raise ProvisioningError("repository path escapes public_html")
    return account, public_html, target


def apply_github_web_permissions(username, account, target):
    web_user, _web_group, _web_gid = detect_web_identity()
    setfacl_bin = system_bin(*SETFACL_BINS)
    find_bin = system_bin(*FIND_BINS)
    run([setfacl_bin, "-R", "-m", f"u:hosting-panel:rwX,u:{web_user}:rX", target])
    run([find_bin, target, "-type", "d", "-exec", setfacl_bin, "-d", "-m", f"u:hosting-panel:rwx,u:{web_user}:r-x", "{}", "+"])


def github_clone(payload):
    username, repository_url, branch, relative_root = validate_github_repository_payload(payload)
    use_ssh = repository_url.startswith("git@github.com:")
    account, _public_html, target = github_repository_paths(username, relative_root)
    target_preexisting = os.path.lexists(target)
    if target_preexisting:
        if (os.path.islink(target) or not os.path.isdir(target) or os.stat(target).st_uid != account.pw_uid
                or next(os.scandir(target), None) is not None):
            raise ProvisioningError("Folder tujuan harus baru atau kosong dan dimiliki oleh akun Anda")
    git_bin = system_bin(*GIT_BINS)
    try:
        run_as_hosting_user(username, [
            git_bin, "-c", "core.symlinks=false", "clone", "--depth", "1",
            "--single-branch", "--branch", branch, repository_url, target,
        ], use_ssh=use_ssh)
        run_as_hosting_user(username, [git_bin, "-C", target, "config", "core.symlinks", "false"])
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
    use_ssh = repository_url.startswith("git@github.com:")
    account, _public_html, target = github_repository_paths(username, relative_root)
    if os.path.islink(target) or not os.path.isdir(target) or os.stat(target).st_uid != account.pw_uid:
        raise ProvisioningError("repository folder is missing or unsafe")
    git_bin = system_bin(*GIT_BINS)
    top_level = run_as_hosting_user(username, [git_bin, "-C", target, "rev-parse", "--show-toplevel"])
    if os.path.realpath(top_level) != os.path.realpath(target):
        raise ProvisioningError("target folder is not the repository root")
    remote = run_as_hosting_user(username, [git_bin, "-C", target, "remote", "get-url", "origin"])
    if strip_suffix(remote.rstrip("/"), ".git").lower() != strip_suffix(repository_url.rstrip("/"), ".git").lower():
        raise ProvisioningError("repository remote does not match the saved GitHub repository")
    run_as_hosting_user(username, [git_bin, "-C", target, "config", "core.symlinks", "false"])
    run_as_hosting_user(username, [
        git_bin, "-C", target, "-c", "core.symlinks=false", "pull", "--ff-only", "origin", branch,
    ], use_ssh=use_ssh)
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
    paths = []
    if domain is not None:
        paths.extend(nginx_candidate_paths(f"{domain}.conf"))
    paths.extend(nginx_candidate_paths(f"hosting-domain-{domain_id}.conf"))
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
            user_markers = [line.strip().split(":", 1)[1].strip() for line in contents.splitlines() if line.strip().startswith("# hosting-user:")]
            owns_by_marker = len(user_markers) == 1 and user_markers[0] == username
            owns_by_root = len(root_lines) == 1 and root_lines[0].startswith(root_prefix)
            if not (owns_by_marker or owns_by_root):
                raise ProvisioningError("domain configuration does not belong to this user")
            if owns_by_root:
                relative_root = root_lines[0][len(root_prefix):]
                if (len(relative_root) > 180
                        or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", relative_root)):
                    raise ProvisioningError("domain configuration has an invalid document root")
        if enabled is not None:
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
        if (account.pw_dir != os_home or account.pw_shell not in NOLOGIN_SHELLS
                or account.pw_gid != private_group.gr_gid):
            raise ProvisioningError("refusing to delete a non-hosting Linux account")

    for path in (os_home, hosting_home):
        if os.path.lexists(path) and (os.path.islink(path) or not os.path.isdir(path)):
            raise ProvisioningError("refusing to delete an unsafe hosting directory")
        if account is not None and os.path.isdir(path) and os.stat(path).st_uid != account.pw_uid:
            raise ProvisioningError("hosting directory is not owned by the matching Linux user")

    nginx_changed = False
    for nginx_available, nginx_enabled in nginx_candidate_paths(f"hosting-{username}.conf"):
        if nginx_enabled is not None:
            nginx_changed = remove_managed_config(nginx_enabled, nginx_available) or nginx_changed
        nginx_changed = remove_managed_config(nginx_available) or nginx_changed
    for domain_id, domain in domain_ids:
        nginx_changed = remove_managed_domain_config(username, domain_id, domain) or nginx_changed
        remove_node_service(domain_id)
    changed_php_versions = []
    for php_ver in set(list(installed_php_versions().keys()) + [PHP_FPM_VERSION]):
        ver_pool, _sock = hosting_php_pool_paths(username, php_ver)
        if remove_managed_config(ver_pool):
            changed_php_versions.append(php_ver)

    if nginx_changed:
        run([system_bin(*NGINX_BINS), "-t"])
        run([system_bin(*SYSTEMCTL_BINS), "reload", "nginx"])
    for php_ver in changed_php_versions:
        run([get_php_runtime(php_ver)["binary"], "-t"])
        schedule_php_fpm_reload_version(php_ver)

    for database_name, database_username in databases:
        database_sql(f"DROP USER IF EXISTS {sql_string(database_username)}@'localhost';\n")
        database_sql(f"DROP DATABASE IF EXISTS `{database_name}`;\n")
    if database_account:
        database_sql(f"DROP USER IF EXISTS {sql_string(database_account)}@'localhost';\n")

    if account is not None:
        run([system_bin(*USERDEL_BINS), username])
    try:
        private_group = grp.getgrnam(username)
    except KeyError:
        private_group = None
    if private_group is not None:
        group_in_use = private_group.gr_mem or any(user.pw_gid == private_group.gr_gid for user in pwd.getpwall())
        if not group_in_use:
            try:
                run([system_bin(*GROUPDEL_BINS), username])
            except ProvisioningError:
                pass
    remove_managed_config(f"/etc/cron.d/hosting-{username}")
    for path in (os_home, hosting_home):
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)

    return {"ok": True, "username": username, "status": "deleted"}


def resolve_user_public_dir(username, relative_dir=""):
    try:
        account = pwd.getpwnam(username)
        private_group = grp.getgrnam(username)
    except KeyError as error:
        raise ProvisioningError("hosting Linux account does not exist") from error
    home = os_home_path(username)
    public_html = public_html_path(username)
    if (account.pw_dir != home or account.pw_shell not in NOLOGIN_SHELLS
            or account.pw_gid != private_group.gr_gid or os.path.islink(public_html)
            or not os.path.isdir(public_html) or os.stat(public_html).st_uid != account.pw_uid):
        raise ProvisioningError("hosting public directory is missing or unsafe")

    clean_rel = (relative_dir or "").strip().strip("/")
    if not clean_rel:
        return account, home, public_html, public_html, ""

    if (len(clean_rel) > 240 or "\x00" in clean_rel
            or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", clean_rel)):
        raise ProvisioningError("invalid working directory inside public_html")

    current = public_html
    for segment in clean_rel.split("/"):
        current = os.path.join(current, segment)
        if os.path.islink(current):
            raise ProvisioningError("working directory cannot traverse symbolic links")
        if not os.path.isdir(current):
            raise ProvisioningError(f"directory does not exist: public_html/{clean_rel}")

    real_pub = os.path.realpath(public_html)
    real_target = os.path.realpath(current)
    if real_target != real_pub and not real_target.startswith(real_pub + os.sep):
        raise ProvisioningError("working directory escapes public_html")
    return account, home, public_html, real_target, clean_rel


def sync_cronjobs(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    account, home, public_html, _target, _rel = resolve_user_public_dir(username, "")
    jobs = payload.get("jobs", [])
    if not isinstance(jobs, list) or len(jobs) > 20:
        raise ProvisioningError("invalid cron job list (max 20)")

    cron_file = f"/etc/cron.d/hosting-{username}"
    if not jobs:
        with SYSTEM_CONFIG_LOCK:
            remove_managed_config(cron_file)
        return {"ok": True, "username": username, "active_jobs": 0}

    logs_dir = os.path.join(home, "logs")
    if not os.path.isdir(logs_dir):
        os.mkdir(logs_dir, 0o700)
        os.chown(logs_dir, account.pw_uid, account.pw_gid)

    lines = [
        f"# Managed by Hosting Panel for user {username}",
        "SHELL=/bin/bash",
        "PATH=/usr/local/bin:/usr/bin:/bin",
        f"HOME={home}",
        f"COMPOSER_HOME={home}/.composer",
        "COMPOSER_NO_INTERACTION=1",
        f"NPM_CONFIG_CACHE={home}/.npm",
        f"TMPDIR={home}/tmp",
        "",
    ]

    for item in jobs:
        if not isinstance(item, dict):
            raise ProvisioningError("invalid cron job entry")
        schedule = item.get("schedule")
        if not isinstance(schedule, str) or len(schedule) > 64 or "\n" in schedule or "\r" in schedule or "\x00" in schedule:
            raise ProvisioningError("invalid cron schedule")
        fields = schedule.strip().split()
        if len(fields) != 5 or any(not re.fullmatch(r"[0-9*,/-]+", f) for f in fields):
            raise ProvisioningError("cron schedule must be a valid 5-field expression")
        working_dir = item.get("working_dir") or ""
        if not isinstance(working_dir, str):
            raise ProvisioningError("invalid cron working directory")
        _acc, _h, _pub, resolved_dir, _clean_rel = resolve_user_public_dir(username, working_dir)
        command = item.get("command")
        if (not isinstance(command, str) or not command.strip() or len(command) > 500
                or "\n" in command or "\r" in command or "\x00" in command):
            raise ProvisioningError("invalid cron command")
        job_name = str(item.get("name", "job")).replace("\n", " ").replace("\r", " ")[:80]
        timeout_bin = system_bin(*TIMEOUT_BINS)
        bash_bin = system_bin(*BASH_BINS)
        wrapped = (
            f"cd {shlex.quote(resolved_dir)} && "
            f"{timeout_bin} --signal=TERM --kill-after=5 300 "
            f"{bash_bin} -c {shlex.quote(command.strip())} "
            f">> {shlex.quote(os.path.join(logs_dir, 'cron.log'))} 2>&1"
        )
        lines.append(f"# {job_name}")
        lines.append(f"{' '.join(fields)} {username} {wrapped}")

    content = "\n".join(lines) + "\n"
    with SYSTEM_CONFIG_LOCK:
        write_config(cron_file, content)
        os.chown(cron_file, 0, 0)
        os.chmod(cron_file, 0o644)

    return {"ok": True, "username": username, "active_jobs": len(jobs)}


def terminal_exec(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    command = payload.get("command")
    if not isinstance(command, str) or not command.strip() or len(command) > 1000 or "\x00" in command:
        raise ProvisioningError("invalid terminal command")
    timeout_sec = payload.get("timeout", 180)
    if type(timeout_sec) is not int or timeout_sec < 5 or timeout_sec > 180:
        timeout_sec = 180

    cwd_input = payload.get("cwd") or ""
    if not isinstance(cwd_input, str):
        raise ProvisioningError("invalid working directory")
    account, home, public_html, workdir, clean_rel = resolve_user_public_dir(username, cwd_input)
    real_pub = os.path.realpath(public_html)

    # Prepare writable cache dirs for composer & npm inside user's home
    for cache_dir in (os.path.join(home, ".composer"), os.path.join(home, ".npm"), os.path.join(home, "tmp")):
        if not os.path.lexists(cache_dir):
            os.mkdir(cache_dir, 0o700)
            os.chown(cache_dir, account.pw_uid, account.pw_gid)

    marker = f"__HOSTPANEL_CWD_{secrets.token_hex(8)}__"
    wrapper = (
        "ulimit -u 512 2>/dev/null || true; "
        "ulimit -f 524288 2>/dev/null || true; "
        f"cd {shlex.quote(workdir)} || exit 1; "
        f"eval {shlex.quote(command.strip())}; "
        "__hp_rc=$?; "
        f"printf '\\n{marker}%s\\n' \"$(pwd -P)\"; "
        "exit $__hp_rc"
    )
    environment = {
        "HOME": home,
        "USER": username,
        "LOGNAME": username,
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "TERM": "xterm-256color",
        "CI": "true",
        "COMPOSER_HOME": os.path.join(home, ".composer"),
        "COMPOSER_NO_INTERACTION": "1",
        "COMPOSER_ALLOW_SUPERUSER": "0",
        "NPM_CONFIG_CACHE": os.path.join(home, ".npm"),
        "TMPDIR": os.path.join(home, "tmp"),
        "GIT_TERMINAL_PROMPT": "0",
    }

    unit_name = f"hosting-term-{username}-{secrets.token_hex(6)}"
    cmd = [
        system_bin(*SYSTEMD_RUN_BINS),
        "--quiet",
        "--pipe",
        "--wait",
        "--collect",
        f"--unit={unit_name}",
        f"--uid={username}",
        f"--gid={username}",
        f"--working-directory={workdir}",
        "-p", "MemoryMax=1536M",
        "-p", "TasksMax=512",
        "-p", "CPUQuota=100%",
        "-p", "NoNewPrivileges=true",
        "-p", "PrivateTmp=true",
        "-p", f"RuntimeMaxSec={timeout_sec}",
    ]
    for key, value in environment.items():
        cmd.extend(["-E", f"{key}={value}"])
    cmd.extend(["--", system_bin(*BASH_BINS), "-c", wrapper])

    started = time.monotonic()
    try:
        completed = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            timeout=timeout_sec + 15,
            check=False,
            env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
        )
        duration_ms = int((time.monotonic() - started) * 1000)
        raw_output = completed.stdout or ""
        exit_code = int(completed.returncode)
    except subprocess.TimeoutExpired:
        duration_ms = int((time.monotonic() - started) * 1000)
        return {
            "ok": True,
            "output": f"Perintah dihentikan karena melebihi batas waktu {timeout_sec} detik.",
            "exit_code": 124,
            "cwd": clean_rel,
            "duration_ms": duration_ms,
        }

    new_rel = clean_rel
    if marker in raw_output:
        before, after = raw_output.rsplit(marker, 1)
        raw_output = before
        reported_pwd = after.splitlines()[0].strip() if after else ""
        if reported_pwd == real_pub:
            new_rel = ""
        elif reported_pwd.startswith(real_pub + os.sep):
            new_rel = reported_pwd[len(real_pub) + 1:]
        elif reported_pwd:
            raw_output = raw_output.rstrip() + "\n[Info] Direktori kerja dibatasi tetap di dalam public_html."

    max_output = 262_144
    if len(raw_output) > max_output:
        raw_output = raw_output[:max_output] + "\n... [output dipotong karena melebihi 256 KB]"

    return {
        "ok": True,
        "output": raw_output,
        "exit_code": exit_code,
        "cwd": new_rel,
        "duration_ms": duration_ms,
    }


def terminal_stream(conn, payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    command = payload.get("command")
    if not isinstance(command, str) or not command.strip() or len(command) > 1000 or "\x00" in command:
        raise ProvisioningError("invalid terminal command")
    timeout_sec = payload.get("timeout", 180)
    if type(timeout_sec) is not int or timeout_sec < 5 or timeout_sec > 180:
        timeout_sec = 180

    cwd_input = payload.get("cwd") or ""
    if not isinstance(cwd_input, str):
        raise ProvisioningError("invalid working directory")
    account, home, public_html, workdir, clean_rel = resolve_user_public_dir(username, cwd_input)
    real_pub = os.path.realpath(public_html)

    for cache_dir in (os.path.join(home, ".composer"), os.path.join(home, ".npm"), os.path.join(home, "tmp")):
        if not os.path.lexists(cache_dir):
            os.mkdir(cache_dir, 0o700)
            os.chown(cache_dir, account.pw_uid, account.pw_gid)

    marker = f"__HOSTPANEL_CWD_{secrets.token_hex(8)}__"
    wrapper = (
        "ulimit -u 512 2>/dev/null || true; "
        "ulimit -f 524288 2>/dev/null || true; "
        f"cd {shlex.quote(workdir)} || exit 1; "
        f"eval {shlex.quote(command.strip())}; "
        "__hp_rc=$?; "
        f"printf '\\n{marker}%s\\n' \"$(pwd -P)\"; "
        "exit $__hp_rc"
    )
    environment = {
        "HOME": home,
        "USER": username,
        "LOGNAME": username,
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "TERM": "xterm-256color",
        "CI": "true",
        "PYTHONUNBUFFERED": "1",
        "COMPOSER_HOME": os.path.join(home, ".composer"),
        "COMPOSER_NO_INTERACTION": "1",
        "COMPOSER_ALLOW_SUPERUSER": "0",
        "NPM_CONFIG_CACHE": os.path.join(home, ".npm"),
        "TMPDIR": os.path.join(home, "tmp"),
        "GIT_TERMINAL_PROMPT": "0",
    }

    unit_name = f"hosting-term-{username}-{secrets.token_hex(6)}"
    cmd = [
        system_bin(*SYSTEMD_RUN_BINS),
        "--quiet",
        "--pipe",
        "--wait",
        "--collect",
        f"--unit={unit_name}",
        f"--uid={username}",
        f"--gid={username}",
        f"--working-directory={workdir}",
        "-p", "MemoryMax=1536M",
        "-p", "TasksMax=512",
        "-p", "CPUQuota=100%",
        "-p", "NoNewPrivileges=true",
        "-p", "PrivateTmp=true",
        "-p", f"RuntimeMaxSec={timeout_sec}",
    ]
    for key, value in environment.items():
        cmd.extend(["-E", f"{key}={value}"])
    cmd.extend(["--", system_bin(*BASH_BINS), "-c", wrapper])

    def send_event(obj):
        conn.sendall(json.dumps(obj, separators=(",", ":")).encode("utf-8") + b"\n")

    started = time.monotonic()
    deadline = started + timeout_sec + 5
    last_sent_at = started
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
    )
    fd = proc.stdout.fileno()
    pending = ""
    total_sent = 0
    max_output = 262_144
    truncated = False
    timed_out = False
    client_gone = False
    marker_tail = ""
    found_marker = False

    def split_safe_emit(buf, m):
        if m in buf:
            before, after = buf.split(m, 1)
            return before, "", True, after
        # Hold back only a trailing substring that could be the start of marker
        max_check = min(len(buf), len(m) - 1)
        for length in range(max_check, 0, -1):
            if m.startswith(buf[-length:]):
                return buf[:-length], buf[-length:], False, ""
        return buf, "", False, ""

    try:
        while True:
            now_mono = time.monotonic()
            remaining = deadline - now_mono
            if remaining <= 0:
                timed_out = True
                break
            ready, _, _ = select.select([fd], [], [], min(0.5, remaining))
            if ready:
                raw_bytes = os.read(fd, 4096)
                if not raw_bytes:
                    break
                text = raw_bytes.decode("utf-8", errors="replace")
                if found_marker:
                    marker_tail += text
                    continue
                pending += text
                emit, pending, found_marker, marker_tail = split_safe_emit(pending, marker)

                if emit and not truncated:
                    if total_sent + len(emit) > max_output:
                        emit = emit[: max(0, max_output - total_sent)] + "\n... [output dipotong karena melebihi 256 KB]\n"
                        truncated = True
                    total_sent += len(emit)
                    try:
                        send_event({"type": "chunk", "data": emit})
                        last_sent_at = time.monotonic()
                    except OSError:
                        client_gone = True
                        break
            else:
                if proc.poll() is not None:
                    break
                if time.monotonic() - last_sent_at >= 5.0:
                    try:
                        send_event({"type": "ping"})
                        last_sent_at = time.monotonic()
                    except OSError:
                        client_gone = True
                        break

        if not found_marker and pending and not client_gone and not truncated:
            try:
                send_event({"type": "chunk", "data": pending})
            except OSError:
                client_gone = True
    finally:
        if timed_out or client_gone:
            try:
                subprocess.run(
                    [system_bin(*SYSTEMCTL_BINS), "stop", f"{unit_name}.service"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=5,
                    check=False,
                )
            except Exception:
                pass
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        else:
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        try:
            proc.stdout.close()
        except Exception:
            pass

    if client_gone:
        return

    duration_ms = int((time.monotonic() - started) * 1000)
    if timed_out:
        send_event({
            "type": "chunk",
            "data": f"\nPerintah dihentikan karena melebihi batas waktu {timeout_sec} detik.\n",
        })
        send_event({
            "type": "done",
            "ok": True,
            "exit_code": 124,
            "cwd": clean_rel,
            "duration_ms": duration_ms,
        })
        return

    new_rel = clean_rel
    if found_marker:
        reported_pwd = marker_tail.splitlines()[0].strip() if marker_tail else ""
        if reported_pwd == real_pub:
            new_rel = ""
        elif reported_pwd.startswith(real_pub + os.sep):
            new_rel = reported_pwd[len(real_pub) + 1:]
        elif reported_pwd:
            send_event({"type": "chunk", "data": "\n[Info] Direktori kerja dibatasi tetap di dalam public_html.\n"})

    send_event({
        "type": "done",
        "ok": True,
        "exit_code": int(proc.returncode or 0),
        "cwd": new_rel,
        "duration_ms": duration_ms,
    })


def build_suspended_vhost(username, domain):
    header = f"# hosting-user: {username}\n# hosting-suspended: true\n"
    html_body = (
        "<!doctype html><html lang='id'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Akun Ditangguhkan</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;"
        "display:grid;place-items:center;min-height:100vh;margin:0;padding:1.5rem}"
        ".card{max-width:460px;padding:2rem;border-radius:1rem;background:#1e293b;"
        "border:1px solid #334155;text-align:center}h1{font-size:1.25rem;margin:0 0 .75rem;color:#fb7185}"
        "p{font-size:.9rem;line-height:1.6;color:#94a3b8;margin:0}</style></head>"
        "<body><div class='card'><h1>Akun Hosting Ditangguhkan</h1>"
        "<p>Layanan untuk situs ini sementara dinonaktifkan oleh administrator. "
        "Silakan hubungi administrator panel hosting untuk informasi lebih lanjut.</p>"
        "</div></body></html>"
    )
    return header + f"""server {{
    listen 127.0.0.1:8000;
    server_name {domain};
    server_tokens off;

    location / {{
        default_type text/html;
        return 503 "{html_body}";
    }}
}}
"""


def find_existing_domain_config(domain_id, domain):
    for filename in (f"{domain}.conf", f"hosting-domain-{domain_id}.conf"):
        for available, enabled in nginx_candidate_paths(filename):
            if os.path.isfile(available) and not os.path.islink(available):
                return available, enabled
    return None, None


def verify_domain_config_owner(available, username, domain):
    try:
        with open(available, encoding="utf-8") as config_file:
            contents = config_file.read()
    except OSError as error:
        raise ProvisioningError("could not inspect domain configuration") from error
    server_names = [line.strip()[12:].rstrip(";").strip() for line in contents.splitlines() if line.strip().startswith("server_name ")]
    root_lines = [line.strip()[5:].rstrip(";").strip() for line in contents.splitlines() if line.strip().startswith("root ")]
    user_markers = [line.strip().split(":", 1)[1].strip() for line in contents.splitlines() if line.strip().startswith("# hosting-user:")]
    public_prefix = public_html_path(username) + "/"
    owns_by_marker = len(user_markers) == 1 and user_markers[0] == username
    owns_by_root = len(root_lines) == 1 and root_lines[0].startswith(public_prefix)
    if len(server_names) != 1 or server_names[0] != domain or not (owns_by_marker or owns_by_root):
        raise ProvisioningError("domain configuration does not belong to this user")


def suspend_user(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    domains = payload.get("domains", [])
    if not isinstance(domains, list) or len(domains) > 100:
        raise ProvisioningError("invalid domain list")

    systemctl_bin = system_bin(*SYSTEMCTL_BINS)
    nginx_changed = False
    stopped_services = 0

    for entry in domains:
        if not isinstance(entry, dict):
            raise ProvisioningError("invalid domain entry")
        domain_id = entry.get("id")
        if type(domain_id) is not int or domain_id < 1:
            raise ProvisioningError("invalid domain id")
        domain = validate_hosting_domain(entry.get("domain"))

        # Stop & disable Node.js systemd unit if owned by this user
        unit_file = node_service_path(domain_id)
        if os.path.isfile(unit_file) and not os.path.islink(unit_file):
            with open(unit_file, encoding="utf-8") as uf:
                if f"User={username}\n" in uf.read():
                    try:
                        run([systemctl_bin, "disable", "--now", node_service_name(domain_id)])
                        stopped_services += 1
                    except ProvisioningError:
                        pass

        available, _enabled = find_existing_domain_config(domain_id, domain)
        if available:
            verify_domain_config_owner(available, username, domain)
            write_config(available, build_suspended_vhost(username, domain))
            nginx_changed = True

    # Pause scheduled cron jobs while account is suspended
    remove_managed_config(f"/etc/cron.d/hosting-{username}")

    if nginx_changed:
        run([system_bin(*NGINX_BINS), "-t"])
        run([systemctl_bin, "reload", "nginx"])

    return {
        "ok": True,
        "username": username,
        "suspended_domains": len(domains),
        "stopped_services": stopped_services,
        "status": "suspended",
    }


def unsuspend_user(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    domains = payload.get("domains", [])
    if not isinstance(domains, list) or len(domains) > 100:
        raise ProvisioningError("invalid domain list")

    account, _home, public_html, _target, _rel = resolve_user_public_dir(username, "")
    systemctl_bin = system_bin(*SYSTEMCTL_BINS)
    nginx_changed = False
    reloaded_php = set()
    started_services = 0

    for entry in domains:
        if not isinstance(entry, dict):
            raise ProvisioningError("invalid domain entry")
        domain_id = entry.get("id")
        if type(domain_id) is not int or domain_id < 1:
            raise ProvisioningError("invalid domain id")
        domain = validate_hosting_domain(entry.get("domain"))
        relative_root = entry.get("document_root", "")
        if (not isinstance(relative_root, str) or len(relative_root) > 180
                or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)*", relative_root)):
            raise ProvisioningError("invalid document root")
        runtime = entry.get("runtime", "php")
        if runtime not in {"static", "php", "node"}:
            runtime = "php"
        requested_version = entry.get("runtime_version")
        runtime_version, runtime_binary = resolve_runtime_version(runtime, requested_version)

        target_root = os.path.join(public_html, *relative_root.split("/"))
        if os.path.commonpath([public_html, target_root]) != public_html:
            raise ProvisioningError("document root escapes public_html")

        fpm_socket = None
        node_port = None
        if runtime == "php":
            _pool_file, fpm_socket, pool_created = create_user_php_pool(username, account, runtime_version)
            if pool_created:
                reloaded_php.add(runtime_version)
        elif runtime == "node":
            preferred = entry.get("node_port")
            node_port = allocate_node_port(preferred if isinstance(preferred, int) else None)
            if os.path.isdir(target_root) and not os.path.islink(target_root):
                configure_node_service(username, account, domain_id, domain, target_root, runtime_binary, node_port)
                started_services += 1

        available, enabled = find_existing_domain_config(domain_id, domain)
        if available:
            verify_domain_config_owner(available, username, domain)
        else:
            available, enabled = nginx_site_paths(f"{domain}.conf")
            if enabled and not os.path.lexists(enabled):
                os.symlink(available, enabled)

        vhost = build_domain_vhost(username, domain, target_root, runtime, fpm_socket=fpm_socket, node_port=node_port)
        write_config(available, vhost)
        nginx_changed = True

    for php_ver in reloaded_php:
        run([get_php_runtime(php_ver)["binary"], "-t"])
        schedule_php_fpm_reload_version(php_ver)

    if nginx_changed:
        run([system_bin(*NGINX_BINS), "-t"])
        run([systemctl_bin, "reload", "nginx"])

    # Restore active cron jobs if provided
    cron_jobs = payload.get("cron_jobs", [])
    if isinstance(cron_jobs, list):
        sync_cronjobs({"username": username, "jobs": cron_jobs})

    return {
        "ok": True,
        "username": username,
        "restored_domains": len(domains),
        "started_services": started_services,
        "status": "active",
    }


def user_disk_usage(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    public_html = public_html_path(username)
    files_bytes = 0
    file_count = 0

    if os.path.isdir(public_html) and not os.path.islink(public_html):
        stack = [public_html]
        while stack:
            current = stack.pop()
            try:
                with os.scandir(current) as it:
                    for entry in it:
                        try:
                            if entry.is_symlink():
                                continue
                            if entry.is_dir(follow_symlinks=False):
                                stack.append(entry.path)
                            elif entry.is_file(follow_symlinks=False):
                                files_bytes += entry.stat(follow_symlinks=False).st_size
                                file_count += 1
                        except OSError:
                            continue
            except OSError:
                continue

    database_bytes = 0
    raw_dbs = payload.get("databases", [])
    if isinstance(raw_dbs, list) and raw_dbs:
        database_prefixes = (username.lower() + "_", "hp" + hashlib.sha256(username.encode()).hexdigest()[:8] + "_")
        valid_dbs = []
        for name in raw_dbs[:100]:
            if (isinstance(name, str) and re.fullmatch(r"[a-z_][a-z0-9_-]{2,63}", name)
                    and name.startswith(database_prefixes)):
                valid_dbs.append(sql_string(name))
        if valid_dbs:
            try:
                sql = (
                    "SELECT COALESCE(SUM(data_length + index_length), 0) "
                    "FROM information_schema.TABLES "
                    f"WHERE table_schema IN ({', '.join(valid_dbs)});\n"
                )
                out = database_sql(sql).strip()
                if out.isdigit():
                    database_bytes = int(out)
            except ProvisioningError:
                database_bytes = 0

    return {
        "ok": True,
        "username": username,
        "files_bytes": files_bytes,
        "database_bytes": database_bytes,
        "total_bytes": files_bytes + database_bytes,
        "file_count": file_count,
    }


def read_tail_file(path, max_lines=100, max_bytes=262_144):
    if os.path.islink(path):
        raise ProvisioningError("log path cannot be a symbolic link")
    if not os.path.isfile(path):
        return "", 0
    file_size = os.path.getsize(path)
    with open(path, "rb") as handle:
        if file_size > max_bytes:
            handle.seek(file_size - max_bytes)
            raw = handle.read(max_bytes)
            # Drop partial first line
            nl = raw.find(b"\n")
            if nl != -1:
                raw = raw[nl + 1:]
        else:
            raw = handle.read()
    lines = raw.decode("utf-8", errors="replace").splitlines()
    return "\n".join(lines[-max_lines:]), file_size


def read_logs(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    source = payload.get("source")
    if source not in {"php", "cron", "node"}:
        raise ProvisioningError("invalid log source")
    lines = payload.get("lines", 100)
    if type(lines) is not int or lines < 10 or lines > 300:
        lines = 100

    _account, home, _pub, _target, _rel = resolve_user_public_dir(username, "")
    logs_dir = os.path.join(home, "logs")
    if os.path.islink(logs_dir):
        raise ProvisioningError("logs directory cannot be a symbolic link")

    if source in {"php", "cron"}:
        filename = "php-error.log" if source == "php" else "cron.log"
        log_path = os.path.join(logs_dir, filename)
        content, file_size = read_tail_file(log_path, max_lines=lines)
        return {
            "ok": True,
            "source": source,
            "content": content,
            "file_size": file_size,
            "lines": lines,
        }

    domain_id = payload.get("domain_id")
    if type(domain_id) is not int or domain_id < 1:
        raise ProvisioningError("invalid domain id")
    unit_file = node_service_path(domain_id)
    if not os.path.isfile(unit_file) or os.path.islink(unit_file):
        return {"ok": True, "source": "node", "content": "", "file_size": 0, "lines": lines}
    with open(unit_file, encoding="utf-8") as uf:
        if f"User={username}\n" not in uf.read():
            raise ProvisioningError("Node.js service does not belong to this hosting user")

    service = node_service_name(domain_id)
    out = run([
        system_bin(*JOURNALCTL_BINS),
        "-u", service,
        "-n", str(lines),
        "--no-pager",
        "-o", "short-iso",
    ])
    return {
        "ok": True,
        "source": "node",
        "service": service,
        "content": out[-262_144:],
        "file_size": len(out.encode("utf-8")),
        "lines": lines,
    }


def clear_log(payload):
    username = validate_os_username(payload)
    if os.geteuid() != 0:
        raise ProvisioningError("provisioner must run with its configured system privileges")
    source = payload.get("source")
    if source not in {"php", "cron"}:
        raise ProvisioningError("only php and cron logs can be cleared")

    _account, home, _pub, _target, _rel = resolve_user_public_dir(username, "")
    logs_dir = os.path.join(home, "logs")
    if os.path.islink(logs_dir):
        raise ProvisioningError("logs directory cannot be a symbolic link")
    filename = "php-error.log" if source == "php" else "cron.log"
    log_path = os.path.join(logs_dir, filename)
    if os.path.islink(log_path):
        raise ProvisioningError("log path cannot be a symbolic link")
    if os.path.isfile(log_path):
        with open(log_path, "wb") as handle:
            handle.truncate(0)
    return {"ok": True, "source": source, "status": "cleared"}


def node_info():
    os_pretty = "Linux"
    try:
        with open("/etc/os-release", encoding="utf-8") as osr:
            for line in osr:
                if line.startswith("PRETTY_NAME="):
                    os_pretty = line.split("=", 1)[1].strip().strip("\"'")
                    break
    except OSError:
        pass
    try:
        web_user, web_group, _gid = detect_web_identity()
    except ProvisioningError:
        web_user, web_group = "unknown", "unknown"
    try:
        disk = shutil.disk_usage(PUBLIC_ROOT if os.path.isdir(PUBLIC_ROOT) else "/")
        disk_total, disk_free = disk.total, disk.free
    except OSError:
        disk_total, disk_free = 0, 0
    try:
        load_avg = list(os.getloadavg())
    except OSError:
        load_avg = [0.0, 0.0, 0.0]
    return {
        "ok": True,
        "hostname": socket.gethostname(),
        "os": os_pretty,
        "web_user": web_user,
        "web_group": web_group,
        "nginx_layout": "sites" if uses_nginx_sites_layout() else "confd",
        "php_versions": sorted(installed_php_versions().keys()),
        "node_versions": sorted(installed_node_versions().keys(), key=int),
        "root_domains": sorted(hosting_root_domains()),
        "disk_total_bytes": disk_total,
        "disk_free_bytes": disk_free,
        "load_avg": [round(x, 2) for x in load_avg],
    }


def dispatch_action(payload):
    action = payload.get("action")
    if action == "node_info":
        return node_info()
    if action == "terminal_exec":
        return terminal_exec(payload)
    if action == "sync_cronjobs":
        return sync_cronjobs(payload)
    if action == "github_get_ssh_key":
        return github_get_ssh_key(payload)
    if action == "github_save_ssh_key":
        return github_save_ssh_key(payload)
    if action == "github_generate_ssh_key":
        return github_generate_ssh_key(payload)
    if action == "github_delete_ssh_key":
        return github_delete_ssh_key(payload)
    if action == "github_clone":
        return github_clone(payload)
    if action == "github_pull":
        return github_pull(payload)
    if action == "user_disk_usage":
        return user_disk_usage(payload)
    if action == "read_logs":
        return read_logs(payload)
    if action == "clear_log":
        return clear_log(payload)

    with SYSTEM_CONFIG_LOCK:
        if action == "create_account":
            return create_account(payload)
        if action == "create_user":
            return create_hosting_user(payload)
        if action == "suspend_user":
            return suspend_user(payload)
        if action == "unsuspend_user":
            return unsuspend_user(payload)
        if action == "create_domain":
            return create_domain(payload)
        if action == "delete_domain":
            return delete_domain(payload)
        if action == "update_domain_root":
            return update_domain_root(payload)
        if action == "restart_domain":
            return restart_domain(payload)
        if action == "create_database":
            return create_hosting_database(payload)
        if action == "delete_database":
            return delete_hosting_database(payload)
        if action == "change_database_password":
            return change_hosting_database_password(payload)
        if action == "delete_user":
            return delete_hosting_user(payload)
        raise ProvisioningError("unsupported provisioning action")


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
    if action == "terminal_stream":
        terminal_stream(conn, payload)
        return
    if action == "restart_domain_stream":
        restart_domain_stream(conn, payload)
        return
    result = dispatch_action(payload)
    conn.sendall(json.dumps(result, separators=(",", ":")).encode("utf-8") + b"\n")


class _HttpStreamAdapter:
    """Adapter exposing sendall() over an HTTP response wfile for NDJSON streaming actions."""

    def __init__(self, wfile):
        self._wfile = wfile

    def sendall(self, data):
        self._wfile.write(data)
        self._wfile.flush()


def serve_http_agent(bind_address, api_token):
    if len(api_token) < 32:
        raise RuntimeError("PROVISIONER_API_TOKEN must be at least 32 characters for HTTP agent mode.")
    host, sep, port_str = bind_address.rpartition(":")
    if not sep or not port_str.isdigit():
        raise RuntimeError(f"Invalid PROVISIONER_LISTEN_HTTP address: {bind_address} (expected host:port)")
    port = int(port_str)
    expected_auth = f"Bearer {api_token}"

    class AgentRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format_str, *args):
            sys.stderr.write(f"[agent] {self.address_string()} - {format_str % args}\n")

        def _authorized(self):
            supplied = self.headers.get("Authorization", "")
            return hmac.compare_digest(supplied, expected_auth)

        def _send_json(self, status_code, body):
            encoded = json.dumps(body, separators=(",", ":")).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            if not self._authorized():
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return
            if self.path == "/health":
                self._send_json(200, node_info())
                return
            self._send_json(404, {"ok": False, "error": "not found"})

        def do_POST(self):
            if not self._authorized():
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return
            if self.path not in {"/rpc", "/stream"}:
                self._send_json(404, {"ok": False, "error": "not found"})
                return
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._send_json(400, {"ok": False, "error": "invalid content length"})
                return
            if content_length < 1 or content_length > MAX_REQUEST:
                self._send_json(413, {"ok": False, "error": "request too large"})
                return
            try:
                raw = self.rfile.read(content_length)
                payload = json.loads(raw.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("payload must be a JSON object")
            except Exception:
                self._send_json(400, {"ok": False, "error": "invalid JSON payload"})
                return

            action = payload.get("action")
            if self.path == "/stream":
                if action not in {"terminal_stream", "restart_domain_stream"}:
                    self._send_json(400, {"ok": False, "error": "unsupported stream action"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                adapter = _HttpStreamAdapter(self.wfile)
                try:
                    if action == "terminal_stream":
                        terminal_stream(adapter, payload)
                    else:
                        restart_domain_stream(adapter, payload)
                except Exception as error:
                    if not isinstance(error, ProvisioningError):
                        traceback.print_exc(file=sys.stderr)
                    msg = str(error) if isinstance(error, ProvisioningError) else "stream failed"
                    try:
                        adapter.sendall(json.dumps({"ok": False, "error": msg}).encode("utf-8") + b"\n")
                    except OSError:
                        pass
                return

            try:
                result = dispatch_action(payload)
                self._send_json(200, result)
            except Exception as error:
                if not isinstance(error, ProvisioningError):
                    traceback.print_exc(file=sys.stderr)
                msg = str(error) if isinstance(error, ProvisioningError) else "provisioning failed"
                self._send_json(422, {"ok": False, "error": msg})

    server = ThreadingHTTPServer((host, port), AgentRequestHandler)
    server.daemon_threads = True
    print(f"Hosting remote node agent listening on http://{host}:{port}", file=sys.stderr)
    server.serve_forever()


def handle_client(conn):
    with conn:
        try:
            conn.settimeout(15)
            process_connection(conn)
        except Exception as error:
            if not isinstance(error, ProvisioningError):
                traceback.print_exc(file=sys.stderr)
            message = str(error) if isinstance(error, ProvisioningError) else "provisioning failed"
            try:
                conn.sendall(json.dumps({"ok": False, "error": message}).encode("utf-8") + b"\n")
            except OSError:
                pass


def main():
    if os.geteuid() != 0:
        print("The provisioner service must run as root.", file=sys.stderr)
        return 1
    listen_http = os.environ.get("PROVISIONER_LISTEN_HTTP", "").strip()
    if listen_http:
        api_token = os.environ.get("PROVISIONER_API_TOKEN", "").strip()
        serve_http_agent(listen_http, api_token)
        return 0
    if os.path.exists(SOCKET_PATH):
        os.unlink(SOCKET_PATH)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(SOCKET_PATH)
    os.chmod(SOCKET_PATH, 0o660)
    group_name = os.environ.get("PROVISIONER_GROUP", "hosting-panel")
    os.chown(SOCKET_PATH, 0, grp.getgrnam(group_name).gr_gid)
    server.listen(32)
    while True:
        conn, _ = server.accept()
        threading.Thread(target=handle_client, args=(conn,), daemon=True).start()


if __name__ == "__main__":
    raise SystemExit(main())
