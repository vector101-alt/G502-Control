"""Match a G502 X pointer to its HID++ interface and battery in Linux sysfs."""
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Mouse:
    event: str
    wired: bool
    raw: str | None = None
    battery: Path | None = None

    def power(self, field):
        if self.battery:
            try:
                return (self.battery / field).read_text().strip()
            except OSError:
                pass


def discover(root=Path('/sys/class')):
    # The receiver keeps its event node even while the mouse is on USB.
    candidates = []
    for node in (root / 'input').glob('event*'):
        dev = node / 'device'
        try:
            if (dev / 'id/vendor').read_text().strip() != '046d':
                continue
            product = (dev / 'id/product').read_text().strip()
            if product not in ('409f', 'c098'):
                continue
            if int((dev / 'capabilities/rel').read_text(), 16) & 3 != 3:
                continue
            phys = (dev / 'phys').read_text().strip()
            candidates.append((product != 'c098', node.name, product, phys))
        except (OSError, ValueError):
            continue
    if not candidates:
        return None
    wireless, event, product, phys = min(candidates)
    event = '/dev/input/' + event
    # USB interface 0 is the pointer, 1 is the keyboard and 2 carries HID++.
    target = phys if wireless else phys.rpartition('/')[0] + '/input2'
    for node in (root / 'hidraw').glob('hidraw*'):
        dev = node / 'device'
        try:
            info = (dev / 'uevent').read_text().splitlines()
            if (f'HID_ID=0003:0000046D:0000{product.upper()}' in info and
                    'HID_PHYS=' + target in info):
                battery = next((dev / 'power_supply').glob('hidpp*'), None)
                return Mouse(event, not wireless, '/dev/' + node.name, battery)
        except OSError:
            continue
    return Mouse(event, not wireless)


def mouse_path():
    mouse = discover()
    return mouse.event if mouse else None


def raw_path():
    mouse = discover()
    return mouse.raw if mouse else None
