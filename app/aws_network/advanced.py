from .edge import accelerator, cloudfront
from .networking import client_vpn, cloud_wan, lattice


def advanced(s, add, sg, apps, vpc):
    cloud_wan.configure(s, add)
    lattice.configure(s, add, sg, vpc)
    client_vpn.configure(s, add, sg, apps, vpc)
    accelerator.configure(s, add)
    cloudfront.configure(s, add)
