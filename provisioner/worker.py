#!/usr/bin/env python3
"""Small, allow-listed root helper for hosting account provisioning."""

import json
import grp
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
ALLOWED_UID = int(os.environ.get("PROVISIONER_ALLOWED_UID", "-1"))
MAX_REQUEST = 16_384
USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{2,31}$")
SUBDOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,48}[a-z0-9])$")
RESERVED_USERS = {"root", "www-data", "nobody", "mysql", "postgres", "daemon", "bin", "sys", "sync"}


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
        raise ProvisioningError(f"system operation failed ({os.path.basename(args[0])})")
    return result.stdout.strip()


def sql_string(value):
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def database_sql(statement):
    return run(
        ["/usr/bin/mariadb", "--protocol=socket", "--user=root", "--batch", "--skip-column-names"],
        input_text=statement,
    )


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
    if runtime not in {"static", "php", "node"}:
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
    home = os.path.join(HOSTING_ROOT, username)
    if os.path.lexists(home):
        raise ProvisioningError("account directory already exists")

    database_name = f"hosting_{account_id}"
    database_user = f"h{account_id}"
    database_password = secrets.token_urlsafe(32)
    database_created = False
    database_user_created = False
    user_created = False

    try:
        run(["/usr/sbin/useradd", "--no-create-home", "--home-dir", home, "--shell", "/usr/sbin/nologin", "--user-group", username])
        user_created = True
        account = pwd.getpwnam(username)

        os.mkdir(home, 0o750)
        web_gid = grp.getgrnam("www-data").gr_gid
        os.chown(home, account.pw_uid, web_gid)
        os.chmod(home, 0o710)
        for folder, mode in (("public_html", 0o2750), ("app", 0o700), ("logs", 0o700), ("tmp", 0o700)):
            path = os.path.join(home, folder)
            os.mkdir(path, mode)
            os.chown(path, account.pw_uid, web_gid if folder == "public_html" else account.pw_gid)
            os.chmod(path, mode)

        db_account = f"{sql_string(database_user)}@'localhost'"
        database_sql(f"CREATE DATABASE `{database_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n")
        database_created = True
        database_sql(f"CREATE USER {db_account} IDENTIFIED BY {sql_string(database_password)};\n")
        database_user_created = True
        database_sql(f"GRANT ALL PRIVILEGES ON `{database_name}`.* TO {db_account};\n")

        return {
            "ok": True,
            "account_id": account_id,
            "username": username,
            "subdomain": subdomain,
            "runtime": runtime,
            "home": home,
            "database_name": database_name,
            "database_username": database_user,
            "database_password": database_password,
            "status": "provisioned",
        }
    except Exception:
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
        if os.path.isdir(home) and not os.path.islink(home):
            shutil.rmtree(home, ignore_errors=True)
        raise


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
    result = create_account(payload)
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
