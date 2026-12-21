"""How often one client may try: wrong passwords per name and address, sign-ups per address and in all.
Only in memory: a restart forgets it, which is fine. Kept apart from server.py so the counting can be
read and tested on its own; server.py calls it inside its LOCK.

The log shows addresses shortened (log_ip); the limits count the full one (client_group)."""
import ipaddress

import accounts

LOGIN_MAX_FAILS = accounts.MAX_FAILS        # wrong passwords in a row for one name ...
LOGIN_LOCK_SECONDS = accounts.LOCK_SECONDS  # ... then that name has to wait 5 minutes
LOGIN_FORGET_SECONDS = 3600       # a count with no wrong password for an hour may be forgotten
# (name, address) -> (wrong passwords in a row, locked until, last try). Only in memory: a restart
# forgets it, which is fine. Per name AND address: a stranger can't lock you out of your own name.
# Behind a reverse proxy the address is only right with KW_TRUST_PROXY=1 (see client_ip in server.py).
FAILED_LOGINS = {}
SIGNUP_MAX = 10                   # tries to create an account per client address ...
SIGNUP_MAX_ALL = 50               # ... and from all addresses together ...
SIGNUP_WINDOW_SECONDS = 3600      # ... within an hour (a bot can't fill the server, nor test many names)
# address (or "*" for all) -> times of its recent sign-up tries. Only in memory, like FAILED_LOGINS.
SIGNUPS = {}


def forget_old_fails(now):
    """Many made-up names fill FAILED_LOGINS. Past 1000 entries, those that are not locked and had no
    wrong password for LOGIN_FORGET_SECONDS go. A running count stays, even if it is not locked yet:
    otherwise a flood of names would reset it and the guessing could go on. Call it inside the LOCK."""
    if len(FAILED_LOGINS) > 1000:
        for old in [w for w, (_, until, last) in FAILED_LOGINS.items()
                    if until < now and last < now - LOGIN_FORGET_SECONDS]:
            del FAILED_LOGINS[old]


def client_group(ip):
    """Who counts as one client for the limits: an IPv4 address, or a whole IPv6 /64 network.
    One home or one server gets a /64 and can use any of its addresses, so counting single
    IPv6 addresses would let one machine try without end."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if address.version == 6 and address.ipv4_mapped:
        return str(address.ipv4_mapped)
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def log_ip(ip):
    """An address as the log shows it: IPv4 without its last part (203.0.113.0/24), IPv6 as its /64.
    Enough to see that many failed logins come from one place, not enough to name one device
    (privacy: what is not stored cannot leak). The limits themselves count the full address,
    and only in memory (FAILED_LOGINS, SIGNUPS)."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return "?"
    if address.version == 6 and address.ipv4_mapped:
        address = address.ipv4_mapped
    return str(ipaddress.ip_network(f"{address}/{24 if address.version == 4 else 64}", strict=False))


def signup_wait(client, now):
    """Seconds this client (client_group) has to wait before its next sign-up try, 0 = it may.
    Counts the try, for the client and for all together (SIGNUP_MAX_ALL: many addresses at once).
    Call it inside the LOCK. Tries older than the window are forgotten here."""
    for key in list(SIGNUPS):
        SIGNUPS[key] = [t for t in SIGNUPS[key] if t > now - SIGNUP_WINDOW_SECONDS]
        if not SIGNUPS[key]:
            del SIGNUPS[key]
    mine, everyone = SIGNUPS.setdefault(client, []), SIGNUPS.setdefault("*", [])
    for recent, limit in ((mine, SIGNUP_MAX), (everyone, SIGNUP_MAX_ALL)):
        if len(recent) >= limit:
            return recent[0] + SIGNUP_WINDOW_SECONDS - now
    mine.append(now)
    everyone.append(now)
    return 0
