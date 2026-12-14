from netmiko import ConnectHandler
from app.core.config import settings

READ_COMMANDS = {
    "cisco_ios": ["show clock", "show interfaces", "show ip route", "show ip arp", "show cdp neighbors detail", "show processes cpu", "show processes memory"],
    "cisco_xe": ["show clock", "show interfaces", "show ip route", "show ip arp", "show lldp neighbors detail", "show processes cpu", "show processes memory"],
    "cisco_asa": ["show interface", "show route", "show arp", "show cpu usage", "show memory"],
}

def collect_device(host: str, device_type: str, name: str | None = None) -> dict:
    if device_type not in READ_COMMANDS:
        raise ValueError(f"Unsupported read-only device type: {device_type}")
    if not settings.device_username or not settings.device_password:
        raise RuntimeError("Set DEVICE_USERNAME and DEVICE_PASSWORD in the environment")
    params = {"device_type": device_type, "host": host, "username": settings.device_username,
              "password": settings.device_password, "secret": settings.device_secret,
              "timeout": 20, "conn_timeout": 15}
    output = {}
    with ConnectHandler(**params) as conn:
        if settings.device_secret and device_type.startswith("cisco"):
            conn.enable()
        for command in READ_COMMANDS[device_type]:
            output[command] = conn.send_command(command, read_timeout=45)
    return {"name": name or host, "host": host, "device_type": device_type, "raw": output}

def send_config(host: str, device_type: str, commands: list[str]) -> str:
    if not settings.allow_device_writes:
        raise PermissionError("Device writes are disabled. Set ALLOW_DEVICE_WRITES=true after lab validation.")
    if device_type not in {"cisco_ios", "cisco_xe"}:
        raise ValueError("This starter SSH executor supports Cisco IOS/IOS-XE only")
    params = {"device_type": device_type, "host": host, "username": settings.device_username,
              "password": settings.device_password, "secret": settings.device_secret, "timeout": 30}
    with ConnectHandler(**params) as conn:
        if settings.device_secret:
            conn.enable()
        return conn.send_config_set(commands)
