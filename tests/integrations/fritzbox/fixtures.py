"""Sample replies of a home router's TR-064 services, its host list and its mesh topology (made up, built from the
documented field names; addresses from documentation ranges, hardware addresses of the locally administered range)."""
import json
from xml.sax.saxutils import escape

USER = "lanloom"
PASSWORD = "correct horse battery"
REALM = "F!Box SOAP-Auth"
SID = "0123456789abcdef"


def mac(n):
    return "02:4C:4C:00:00:%02X" % n


BOX, REPEATER, NAS, PRINTER, TABLET, PHONE, OLD = (mac(n) for n in (1, 2, 0x10, 0x11, 0x20, 0x21, 0x30))
BOX_IP = "192.168.178.1"
SOFTWARE = "154.07.57"
FIRMWARE = "7.57"

# (mac, ip, name, interface, port, active)
HOSTS = [
    (REPEATER, "192.168.178.2", "Repeater upstairs", "802.11", 0, True),
    (NAS, "192.168.178.20", "NAS", "Ethernet", 2, True),
    (PRINTER, "192.168.178.31", "Office printer", "Ethernet", 3, True),
    (TABLET, "192.168.178.52", "Kitchen tablet", "802.11", 0, True),
    (PHONE, "192.168.178.53", "Phone", "802.11", 0, True),
    (OLD, "192.168.178.60", "Old laptop", "802.11", 0, False),
]


def envelope(service: str, action: str, out: dict) -> bytes:
    inner = "".join("<%s>%s</%s>" % (k, escape(str(v)), k) for k, v in out.items())
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><u:%sResponse xmlns:u="%s">%s</u:%sResponse>'
            '</s:Body></s:Envelope>' % (action, service, inner, action)).encode("utf-8")


def fault(code: int, desc: str = "error") -> bytes:
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body><s:Fault><faultcode>s:Client</faultcode>'
            '<faultstring>UPnPError</faultstring><detail><UPnPError xmlns="urn:dslforum-org:control-1-0"><errorCode>%d</errorCode>'
            '<errorDescription>%s</errorDescription></UPnPError></detail></s:Fault></s:Body></s:Envelope>' % (code, desc)).encode("utf-8")


def hostlist_xml(hosts=HOSTS, guests=()) -> bytes:
    """``guests``: hardware addresses whose entry carries the guest flag."""
    items = []
    for i, (m, ip, name, iface, port, active) in enumerate(hosts):
        items.append("<Item><Index>%d</Index><IPAddress>%s</IPAddress><MACAddress>%s</MACAddress><Active>%d</Active>"
                     "<HostName>%s</HostName><InterfaceType>%s</InterfaceType><X_AVM-DE_Port>%d</X_AVM-DE_Port>"
                     "<X_AVM-DE_Speed>0</X_AVM-DE_Speed><X_AVM-DE_UpdateAvailable>0</X_AVM-DE_UpdateAvailable>"
                     "<X_AVM-DE_UpdateSuccessful>unknown</X_AVM-DE_UpdateSuccessful><X_AVM-DE_InfoURL/><X_AVM-DE_Model/>"
                     "<X_AVM-DE_URL/><X_AVM-DE_Guest>%d</X_AVM-DE_Guest><X_AVM-DE_RequestClient>0</X_AVM-DE_RequestClient>"
                     "<X_AVM-DE_VPN>0</X_AVM-DE_VPN><X_AVM-DE_WANAccess>granted</X_AVM-DE_WANAccess>"
                     "<X_AVM-DE_Disallow>0</X_AVM-DE_Disallow><X_AVM-DE_IsMeshable>0</X_AVM-DE_IsMeshable><Priority>0</Priority>"
                     "<FriendlyName>%s</FriendlyName><FriendlyNameIsWriteable>1</FriendlyNameIsWriteable></Item>"
                     % (i, ip, m, 1 if active else 0, escape(name), iface, port, 1 if m in guests else 0, escape(name)))
    return ('<?xml version="1.0" encoding="utf-8"?><List>%s</List>' % "".join(items)).encode("utf-8")


def _node(uid, name, mac_, ip, role="unknown", meshed=False, model="", fw="", ifaces=()):
    return {"uid": uid, "device_name": name, "device_model": model, "device_firmware_version": fw, "device_mac_address": mac_,
            "ip_address": ip, "is_meshed": meshed, "mesh_role": role, "meshd_version": "3.19" if meshed else "",
            "node_interfaces": [dict(i) for i in ifaces]}


def _iface(uid, name, typ, mac_, links=()):
    return {"uid": uid, "name": name, "type": typ, "mac_address": mac_, "blocking_state": "UNKNOWN", "node_links": list(links)}


def _link(uid, typ, a, b, ia, ib, state="CONNECTED"):
    return {"uid": uid, "type": typ, "state": state, "node_1_uid": a, "node_2_uid": b, "node_interface_1_uid": ia,
            "node_interface_2_uid": ib, "max_data_rate_rx": 866000, "max_data_rate_tx": 866000, "cur_data_rate_rx": 433000,
            "cur_data_rate_tx": 433000}


def mesh_doc(repeater_up: bool = True, order_swapped: bool = False) -> dict:
    """The mesh of the sample home: the box (master) with a repeater on the 5 GHz radio, a NAS on LAN 2, a printer on
    LAN 3, a tablet on the box' 2.4 GHz radio and a phone on the repeater's 2.4 GHz radio. ``order_swapped`` lists
    the two ends of every link the other way round (the parent must not depend on the order)."""
    def lk(uid, typ, a, b, ia, ib, state="CONNECTED"):
        return _link(uid, typ, b, a, ib, ia, state) if order_swapped else _link(uid, typ, a, b, ia, ib, state)

    nodes = [
        _node("n-box", "fritz.box", BOX, BOX_IP, "master", True, "FRITZ!Box 7590", FIRMWARE, [
            _iface("i-box-lan2", "LAN:2", "LAN", BOX, [lk("l-nas", "LAN", "n-box", "n-nas", "i-box-lan2", "i-nas")]),
            _iface("i-box-lan3", "LAN:3", "LAN", BOX, [lk("l-printer", "LAN", "n-box", "n-printer", "i-box-lan3", "i-printer")]),
            _iface("i-box-5g", "AP:5G:0", "WLAN", BOX, [lk("l-rep", "WLAN", "n-box", "n-rep", "i-box-5g", "i-rep-sta",
                                                         "CONNECTED" if repeater_up else "DISCONNECTED")]),
            _iface("i-box-2g", "AP:2G:0", "WLAN", BOX, [lk("l-tablet", "WLAN", "n-box", "n-tablet", "i-box-2g", "i-tablet")])]),
        _node("n-rep", "Repeater upstairs", REPEATER, "192.168.178.2", "slave", True, "FRITZ!Repeater 6000", "7.57", [
            _iface("i-rep-sta", "STA:5G:0", "WLAN", REPEATER),
            _iface("i-rep-2g", "AP:2G:0", "WLAN", REPEATER, [lk("l-phone", "WLAN", "n-rep", "n-phone", "i-rep-2g", "i-phone")])]),
        _node("n-nas", "NAS", NAS, "192.168.178.20", ifaces=[_iface("i-nas", "LAN:1", "LAN", NAS)]),
        _node("n-printer", "Office printer", PRINTER, "192.168.178.31", ifaces=[_iface("i-printer", "LAN:1", "LAN", PRINTER)]),
        _node("n-tablet", "Kitchen tablet", TABLET, "192.168.178.52", ifaces=[_iface("i-tablet", "STA:2G:0", "WLAN", TABLET)]),
        _node("n-phone", "Phone", PHONE, "192.168.178.53", ifaces=[_iface("i-phone", "STA:2G:0", "WLAN", PHONE)]),
    ]
    return {"schema_version": "1.9", "nodes": nodes}


def mesh_json(**kw) -> bytes:
    return json.dumps(mesh_doc(**kw)).encode("utf-8")


# TR-064 answers by (control path, action)
def services() -> dict:
    return {
        ("/upnp/control/deviceinfo", "GetInfo"): {"NewManufacturerName": "AVM", "NewModelName": "FRITZ!Box 7590",
            "NewSerialNumber": "SERIAL-DO-NOT-KEEP", "NewSoftwareVersion": SOFTWARE, "NewHardwareVersion": "FRITZ!Box 7590",
            "NewUpTime": "864000", "NewDeviceLog": "log line that must never be kept 203.0.113.9"},
        ("/upnp/control/lanhostconfigmgm", "GetInfo"): {"NewDHCPServerEnable": "1", "NewMinAddress": "192.168.178.20",
            "NewMaxAddress": "192.168.178.200", "NewIPRouters": BOX_IP, "NewSubnetMask": "255.255.255.0", "NewDNSServers": BOX_IP},
        ("/upnp/control/lanethernetifcfg", "GetInfo"): {"NewEnable": "1", "NewStatus": "Up", "NewMACAddress": BOX},
        ("/upnp/control/wanipconnection1", "GetStatusInfo"): {"NewConnectionStatus": "Connected", "NewLastConnectionError": "ERROR_NONE",
            "NewUptime": "3600"},
        ("/upnp/control/userif", "GetInfo"): {"NewUpgradeAvailable": "1", "NewX_AVM-DE_Version": "154.07.58",
            "NewX_AVM-DE_DownloadURL": "http://203.0.113.9/firmware-do-not-keep.bin", "NewX_AVM-DE_InfoURL": "http://203.0.113.9/info-do-not-keep",
            "NewPasswordRequired": "1", "NewWarrantyDate": "0"},
        ("/upnp/control/wanpppconn1", "GetStatusInfo"): {"NewConnectionStatus": "Unconfigured", "NewLastConnectionError": "ERROR_NONE",
            "NewUptime": "0"},
    }


# ---------------------------------------------------------------------------- wireless (XF3)
# Field names: AVM TR-064 WLANConfiguration (document version 49, 2026-03-10): GetInfo table 2 (NewSSID, NewChannel, NewStandard,
# NewBSSID, NewBeaconType, NewX_AVM-DE_FrequencyBand), X_AVM-DE_GetWLANExtInfo table 35 (NewX_AVM-DE_APEnabled, ...APType normal|guest,
# ...TimeoutActive, ...UserIsolation), X_AVM-DE_GetWLANDeviceListPath section 2.23 (the XML example: AssociatedDeviceMACAddress,
# AssociatedDeviceIPAddress, X_AVM-DE_Speed, X_AVM-DE_SignalStrength, AssociatedDeviceChannel, AssociatedDeviceGuest; channel 0 = connected
# to no access point), GetTotalAssociations 2.19 and GetGenericAssociatedDeviceInfo 2.20 (argument NewAssociatedDeviceIndex).
# Source: https://fritz.support/resources/TR-064_WLAN_Configuration.pdf
GUEST_PHONE, GUEST_LAN = mac(0x40), mac(0x41)
GUEST_HOSTS = [(GUEST_PHONE, "192.168.179.20", "Guest phone", "802.11", 0, True),
               (GUEST_LAN, "192.168.179.21", "Guest TV", "Ethernet", 4, True)]
FREQ = {"2.4": "2400", "5": "5000", "6": "6000"}


def wlan_ap(band: str, guest: bool = False, ssid: str = None, channel: int = 1, isolation: bool = False, timed: bool = False,
            beacon: str = "11iandWPA3", enabled: bool = True) -> dict:
    """One WLANConfiguration service of the box: (GetInfo answer, ExtInfo answer)."""
    return {"info": {"NewEnable": "1" if enabled else "0", "NewStatus": "Up" if enabled else "Disabled", "NewChannel": str(channel),
                     "NewSSID": ssid or ("Guest" if guest else "Home"), "NewBeaconType": beacon, "NewStandard": "ax",
                     "NewBSSID": mac(0x50 + (0x10 if guest else 0) + int(float(band))), "NewBasicEncryptionModes": "AESCCMP",
                     "NewBasicAuthenticationMode": "none", "NewMinCharsPSK": "8", "NewMaxCharsPSK": "63",
                     "NewX_AVM-DE_FrequencyBand": FREQ[band], "NewX_AVM-DE_WLANGlobalEnable": "1"},
            "ext": {"NewX_AVM-DE_APEnabled": "1" if enabled else "0", "NewX_AVM-DE_APType": "guest" if guest else "normal",
                    "NewX_AVM-DE_FrequencyBand": FREQ[band], "NewX_AVM-DE_TimeoutActive": "1" if timed else "0",
                    "NewX_AVM-DE_Timeout": "30", "NewX_AVM-DE_TimeRemain": "20",
                    "NewX_AVM-DE_UserIsolation": "1" if isolation else "0", "NewX_AVM-DE_EncryptionMode": "11i"}}


def wlan_services(order: str = "guest_last", isolation: bool = True, timed: bool = False, with_6ghz: bool = True) -> dict:
    """TR-064 answers of WLANConfiguration:1..4. ``guest_last``: 2.4, 5, 6 GHz and the guest access on index 4;
    ``guest_third``: the guest access on index 3 and 6 GHz on index 4 (which index is which band is only in the answers)."""
    home24, home5 = wlan_ap("2.4", channel=6), wlan_ap("5", channel=100)
    home6 = wlan_ap("6", channel=37) if with_6ghz else None
    guest = wlan_ap("2.4", guest=True, channel=6, isolation=isolation, timed=timed)
    seq = [home24, home5, home6, guest] if order == "guest_last" else [home24, home5, guest, home6]
    out = {}
    for n, ap in enumerate(seq, 1):
        if ap is None:
            continue
        path = "/upnp/control/wlanconfig%d" % n
        out[(path, "GetInfo")] = ap["info"]
        out[(path, "X_AVM-DE_GetWLANExtInfo")] = ap["ext"]
    return out


# (mac, ip, signal %, rate Mbit/s, channel, guest)
WLAN_CLIENTS = [(REPEATER, "192.168.178.2", 80, 866, 100, False), (TABLET, "192.168.178.52", 74, 144, 6, False),
                (PHONE, "192.168.178.53", 52, 433, 100, False), (GUEST_PHONE, "192.168.179.20", 81, 144, 6, True)]


def wlan_list_xml(clients=WLAN_CLIENTS) -> bytes:
    items = []
    for i, (m, ip, sig, rate, ch, guest) in enumerate(clients, 1):
        items.append("<Item><AssociatedDeviceIndex>%d</AssociatedDeviceIndex><AssociatedDeviceMACAddress>%s</AssociatedDeviceMACAddress>"
                     "<AssociatedDeviceIPAddress>%s</AssociatedDeviceIPAddress><AssociatedDeviceAuthState>1</AssociatedDeviceAuthState>"
                     "<X_AVM-DE_Speed>%d</X_AVM-DE_Speed><X_AVM-DE_SignalStrength>%d</X_AVM-DE_SignalStrength>"
                     "<AssociatedDeviceChannel>%d</AssociatedDeviceChannel><X_AVM-DE_ChannelWidth>0</X_AVM-DE_ChannelWidth>"
                     "<AssociatedDeviceGuest>%d</AssociatedDeviceGuest></Item>" % (i, m, ip, rate, sig, ch, 1 if guest else 0))
    return ('<?xml version="1.0" encoding="UTF-8"?><List><TotalAssociations>%d</TotalAssociations>%s</List>'
            % (len(clients), "".join(items))).encode("utf-8")


# ---------------------------------------------------------------------------- the internet line (XF4)
# Field names: the box maker's TR-064 papers (https://fritz.support/resources/): WANCommonInterfaceConfig version 22 (2026-02-25), tables 1
# (GetCommonLinkProperties), 8 (X_AVM-DE_GetAddonInfos), 9 and 10 (X_AVM-DE_GetOnlineMonitor, bytes per second); WANDSLInterfaceConfig
# version 9 (2025-08-07), tables 1, 2, 6 (noise margin and attenuation in tenths of a dB, rates in kbit/s); X_AVM-DE_WANFiber version 2
# (2025-08-08), tables 1, 3, 5 and 8 (levels in dBm/1000); WANIPConnection version 7 (2025-12-18), GetInfo with the two IPv6 fields.
# Everything below is made up; the external address is from the documentation range and must never be kept.
EXTERNAL_IP = "203.0.113.77"
SECRETS = ("SFP-SERIAL-DO-NOT-KEEP", "GPON-SERIAL-DO-NOT-KEEP", "PON-DO-NOT-KEEP", EXTERNAL_IP)
FIBER_PATH = "/upnp/control/x_fibercfg"
COMMON = "/upnp/control/wancommonifconfig1"
DSL = "/upnp/control/wandslifconfig1"
WANIP_PATH = "/upnp/control/wanipconnection1"


def tr64desc_xml(fiber_path: str = FIBER_PATH) -> bytes:
    """The box's public description: the services with their control paths (only the ones that matter here)."""
    rows = [("urn:dslforum-org:service:WANCommonInterfaceConfig:1", COMMON), ("urn:dslforum-org:service:WANDSLInterfaceConfig:1", DSL),
            ("urn:dslforum-org:service:X_AVM-DE_WANFiber:1", fiber_path)]
    items = "".join("<service><serviceType>%s</serviceType><serviceId>x</serviceId><controlURL>%s</controlURL><eventSubURL>%s</eventSubURL>"
                    "<SCPDURL>/x.xml</SCPDURL></service>" % (t, c, c) for t, c in rows)
    return ('<?xml version="1.0"?><root xmlns="urn:dslforum-org:device-1-0"><device><deviceType>urn:dslforum-org:device:InternetGatewayDevice:1'
            '</deviceType><serviceList>%s</serviceList></device></root>' % items).encode("utf-8")


def monitor_answer(down=(100000, 120000, 110000), up=(20000, 22000, 18000)) -> dict:
    """``X_AVM-DE_GetOnlineMonitor``: the last readings as comma separated lists (bytes per second)."""
    return {"NewTotalNumberSyncGroups": "1", "NewSyncGroupName": "ppp0", "NewSyncGroupMode": "VDSL", "Newmax_ds": "13500000", "Newmax_us": "5000000",
            "Newds_current_bps": ",".join(map(str, down)), "Newmc_current_bps": "0,0,0", "Newus_current_bps": ",".join(map(str, up)),
            "Newprio_realtime_bps": "1000,1000,1000", "Newprio_high_bps": "2000,2000,2000", "Newprio_default_bps": "15000,17000,13000",
            "Newprio_low_bps": "2000,2000,2000"}


def dsl_services(snr_down: int = 71, snr_up: int = 62, retrain: int = 3) -> dict:
    """DSL line: access type DSL, link rates, the DSL services. ``snr_*`` in tenths of a dB."""
    info = {"NewEnable": "1", "NewStatus": "Up", "NewDataPath": "Fast", "NewUpstreamCurrRate": "38000", "NewDownstreamCurrRate": "108000",
            "NewUpstreamMaxRate": "45000", "NewDownstreamMaxRate": "120000", "NewUpstreamNoiseMargin": str(snr_up),
            "NewDownstreamNoiseMargin": str(snr_down), "NewUpstreamAttenuation": "105", "NewDownstreamAttenuation": "134",
            "NewATURVendor": "00000000", "NewATURCountry": "0", "NewUpstreamPower": "0", "NewDownstreamPower": "0"}
    return {
        (COMMON, "GetCommonLinkProperties"): {"NewWANAccessType": "DSL", "NewLayer1UpstreamMaxBitRate": "40000000",
            "NewLayer1DownstreamMaxBitRate": "115000000", "NewPhysicalLinkStatus": "Up"},
        (COMMON, "X_AVM-DE_GetAddonInfos"): {"NewX_AVM-DE_ManualDownstream": "0", "NewX_AVM-DE_ManualUpstream": "0",
            "NewX_AVM-DE_SyncDownstream": "108000000", "NewX_AVM-DE_SyncUpstream": "38000000", "NewX_AVM-DE_BruttoDownstream": "105000000",
            "NewX_AVM-DE_BruttoUpstream": "37000000", "NewX_AVM-DE_TariffDataRateDownstream": "100000000",
            "NewX_AVM-DE_TariffDataRateUpstream": "40000000", "NewX_AVM-DE_L2Downstream": "104000000", "NewX_AVM-DE_L2Upstream": "36000000",
            "NewX_AVM-DE_WANAccessType": "DSL"},
        (COMMON, "X_AVM-DE_GetOnlineMonitor"): monitor_answer(),
        (DSL, "GetInfo"): info,
        (DSL, "GetStatisticsTotal"): {"NewReceiveBlocks": "1", "NewTransmitBlocks": "1", "NewCellDelin": "0", "NewLinkRetrain": str(retrain),
            "NewInitErrors": "0", "NewInitTimeouts": "0", "NewLossOfFraming": "0", "NewErroredSecs": "30", "NewSeverelyErroredSecs": "2",
            "NewFECErrors": "5000", "NewATUCFECErrors": "0", "NewHECErrors": "0", "NewATUCHECErrors": "0", "NewATUCCRCErrors": "0",
            "NewCRCErrors": "17"},
        (DSL, "X_AVM-DE_GetDSLInfo"): dict(info, NewSNRGds="1", NewSNRGus="1", NewSNRpsds="", NewSNRpsus="", NewSNRMTds="0", NewSNRMTus="0",
            NewLATNds="", NewLATNus="", NewFECErrors="5000", NewCRCErrors="17", NewLinkStatus="Up", NewModulationType="VDSL",
            NewCurrentProfile="35b"),
        (WANIP_PATH, "GetInfo"): {"NewConnectionStatus": "Connected", "NewUptime": "3600", "NewExternalIPAddress": EXTERNAL_IP,
            "NewX_AVM-DE_IPv6ConnectionStatus": "Connected", "NewX_AVM-DE_IPv6Uptime": "3500"},
    }


def fiber_services(mode: str = "AON", level: int = -19500, resyncs: int = 1, fiber_path: str = FIBER_PATH) -> dict:
    """Optical line: access type fibre, the levels (dBm/1000), the optical service on ``fiber_path``; GPON adds its extra reply."""
    out = {
        (COMMON, "GetCommonLinkProperties"): {"NewWANAccessType": "X_AVM-DE_Fiber", "NewLayer1UpstreamMaxBitRate": "1000000000",
            "NewLayer1DownstreamMaxBitRate": "1000000000", "NewPhysicalLinkStatus": "Up"},
        (COMMON, "X_AVM-DE_GetAddonInfos"): {"NewX_AVM-DE_SyncDownstream": "1000000000", "NewX_AVM-DE_SyncUpstream": "1000000000",
            "NewX_AVM-DE_BruttoDownstream": "0", "NewX_AVM-DE_BruttoUpstream": "0", "NewX_AVM-DE_TariffDataRateDownstream": "500000000",
            "NewX_AVM-DE_TariffDataRateUpstream": "250000000", "NewX_AVM-DE_WANAccessType": "Fiber"},
        (COMMON, "X_AVM-DE_GetOnlineMonitor"): monitor_answer(),
        (fiber_path, "GetInfo"): {"NewOpticalSignalLevel": str(level), "NewLowerOpticalThreshold": "-28000", "NewUpperOpticalThreshold": "-8000",
            "NewTransmitOpticalLevel": "2000", "NewLowerTransmitPowerThreshold": "-3000", "NewUpperTransmitPowerThreshold": "7000",
            "NewSFPVendor": "Maker", "NewSFPPartNumber": "P1", "NewSFPSerialNumber": "SFP-SERIAL-DO-NOT-KEEP", "NewSFPType": "1",
            "NewTXWaveLength": "1310", "NewFiberMode": mode},
        (fiber_path, "GetStatistics"): {"NewBytesSent": "1", "NewBytesReceived": "1", "NewPacketsSent": "1", "NewPacketsReceived": "1",
            "NewPacketErrorsSent": "0", "NewPacketErrorsReceived": "4", "NewPacketsMulticast": "0", "NewConnectionRateDown": "1000000",
            "NewConnectionRateUp": "1000000", "NewBestTrainState": "0", "NewResyncs": str(resyncs), "NewMinutesInShowtime": "5000"},
        (WANIP_PATH, "GetInfo"): {"NewConnectionStatus": "Connected", "NewUptime": "3600", "NewExternalIPAddress": EXTERNAL_IP,
            "NewX_AVM-DE_IPv6ConnectionStatus": "Unconfigured", "NewX_AVM-DE_IPv6Uptime": "0"},
    }
    if mode == "GPON":
        out[(fiber_path, "GetInfoGPON")] = {"NewGponSerial": "GPON-SERIAL-DO-NOT-KEEP", "NewPONId": "PON-DO-NOT-KEEP", "NewONUId": "77",
                                            "NewUNIType": "VEIP", "NewGEMPortCount": "3"}
    return out


def cable_services() -> dict:
    """Cable (DOCSIS): the access type is all there is; the paper documents no levels."""
    return {
        (COMMON, "GetCommonLinkProperties"): {"NewWANAccessType": "X_AVM-DE_Cable", "NewLayer1UpstreamMaxBitRate": "50000000",
            "NewLayer1DownstreamMaxBitRate": "1000000000", "NewPhysicalLinkStatus": "Up"},
        (COMMON, "X_AVM-DE_GetAddonInfos"): {"NewX_AVM-DE_SyncDownstream": "0", "NewX_AVM-DE_SyncUpstream": "0",
            "NewX_AVM-DE_WANAccessType": "Cable"},
        (COMMON, "X_AVM-DE_GetOnlineMonitor"): monitor_answer(),
        (WANIP_PATH, "GetInfo"): {"NewConnectionStatus": "Connected", "NewUptime": "3600", "NewExternalIPAddress": EXTERNAL_IP,
            "NewX_AVM-DE_IPv6ConnectionStatus": "Connected", "NewX_AVM-DE_IPv6Uptime": "3000"},
    }


def client_services() -> dict:
    """The box used as an IP client behind another router: no connection of its own."""
    return {
        (COMMON, "GetCommonLinkProperties"): {"NewWANAccessType": "unknown", "NewLayer1UpstreamMaxBitRate": "0",
            "NewLayer1DownstreamMaxBitRate": "0", "NewPhysicalLinkStatus": "Unavailable"},
        (COMMON, "X_AVM-DE_GetAddonInfos"): {"NewX_AVM-DE_WANAccessType": "IP-Client"},
        (WANIP_PATH, "GetStatusInfo"): {"NewConnectionStatus": "Unconfigured", "NewLastConnectionError": "ERROR_NONE", "NewUptime": "0"},
    }
