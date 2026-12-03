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


# ---------------------------------------------------------------------------- mesh schema v8.7 (made-up values, documented field names)
# Field names, units and directions follow the vendor's published mesh schema (Mesh-Topology_Schema_v8.7.json, section
# node_links / node_interfaces): cur_data_rate_rx = kbit/s from node 2 to node 1, cur_data_rate_tx = node 1 to node 2,
# rx_rcpi = power measured at node 1, tx_rcpi = measured at node 2, 255 = unknown, link_detected / cur_data_rate / is_upstream /
# blocking_state on LAN interfaces, learned_via_lldp on links, device_id (chassis id) and device_name_lldp on nodes.
SWITCH = mac(0x60)                     # device_mac_address of the switch
SWITCH_CHASSIS = mac(0x61)             # its LLDP chassis id (what an SNMP reading of the same switch calls it)
MEDIA = mac(0x62)
V87_PHONE_DBM = -83                    # the phone clings to the repeater
V87_TABLET_DBM = -58


def rcpi(dbm):
    """The encoding of the mesh list: RCPI = 2 * (dBm + 110)."""
    return int(2 * (dbm + 110))


def v87_link(uid, typ, a, b, ia, ib, rx=866000, tx=866000, max_rx=1200000, max_tx=1200000, rcpi_1=255, rcpi_2=255, lldp=None,
             state="CONNECTED", rsni=255):
    return {"uid": uid, "type": typ, "state": state, "last_connected": 1_800_000_000, "node_1_uid": a, "node_2_uid": b,
            "node_interface_1_uid": ia, "node_interface_2_uid": ib, "max_data_rate_rx": max_rx, "max_data_rate_tx": max_tx,
            "cur_data_rate_rx": rx, "cur_data_rate_tx": tx, "cur_availability_rx": 255, "cur_availability_tx": 96,
            "learned_via_lldp": lldp, "rx_rsni": rsni, "tx_rsni": rsni, "rx_rcpi": rcpi_1, "tx_rcpi": rcpi_2}


def v87_lan(uid, name, mac_, links=(), detected=True, rate=1000000, upstream=None, blocked=False, lldp=None):
    return {"uid": uid, "name": name, "type": "LAN", "mac_address": mac_, "node_uid": "", "blocking_state": "BLOCKED" if blocked else "NOT_BLOCKED",
            "is_upstream": upstream, "link_detected": detected, "cur_data_rate": rate if detected else None, "lldp_active": lldp,
            "node_links": list(links)}


def v87_wlan(uid, name, mac_, links=(), opmode="AP", ssid="Home", channel=100, width="80 MHz", util=18, anpi=rcpi(-92)):
    return {"uid": uid, "name": name, "type": "WLAN", "mac_address": mac_, "node_uid": "", "opmode": opmode, "ssid": ssid,
            "current_channel": channel, "current_channel_info": {"primary_freq": 5500000, "channel_width": width},
            "channel_utilization": util, "anpi": anpi, "phymodes": ["AX"], "node_links": list(links)}


def v87_node(uid, name, mac_, ip, role="unknown", model="", fw="", ifaces=(), **extra):
    n = {"uid": uid, "device_name": name, "device_model": model, "device_firmware_version": fw, "device_mac_address": mac_,
         "ip_addresses": [{"version": "V4", "value": ip + "/24", "attributes": []}], "is_meshed": role != "unknown", "mesh_role": role,
         "meshd_version": "3.19" if role != "unknown" else "0.0", "node_interfaces": [dict(i) for i in ifaces]}
    n.update(extra)
    return n


def mesh_doc_v87(swap=False, blocked=False, unknown_signal=False, switch_class="NETWORK_SWITCH", with_switch_chassis=True) -> dict:
    """Box (master) with: LAN 1 -> a switch (cable learned over LLDP, 1 Gbit/s) with a media player behind it, LAN 2 -> NAS, LAN 4
    without a cable; a repeater on the 5 GHz radio (866 Mbit/s, -61 dBm), a tablet (-58 dBm) on the box' 2.4 GHz radio, a phone
    on the repeater's 2.4 GHz radio (-83 dBm, unknown when ``unknown_signal``); a guest network radio that is no radio cell.
    ``swap`` lists the two ends of every link the other way round; ``blocked`` lets the repeater block its LAN port."""
    flip = (("rx", "tx", 866000), ("max_rx", "max_tx", 1200000), ("rcpi_1", "rcpi_2", 255))

    def lk(uid, typ, a, b, ia, ib, **kw):
        if swap:                                         # the other end first: node 1 is now the child, so every pair swaps its roles
            for x, y, default in flip:
                kw[x], kw[y] = kw.get(y, default), kw.get(x, default)
            return v87_link(uid, typ, b, a, ib, ia, **kw)
        return v87_link(uid, typ, a, b, ia, ib, **kw)

    sig = (lambda d: 255) if unknown_signal else rcpi
    switch_extra = {"device_name_lldp": "sample-switch", "device_class": switch_class, "device_capabilities": ["BRIDGE"]}
    if with_switch_chassis:
        switch_extra["device_id"] = {"subtype": "MAC_ADDRESS", "value": SWITCH_CHASSIS.upper()}
    nodes = [
        v87_node("n-box", "fritz.box", BOX, BOX_IP, "master", "FRITZ!Box 7590", "154.07.57-99999", [
            v87_lan("b-l1", "LAN:1", BOX, [lk("l-sw", "LAN", "n-box", "n-sw", "b-l1", "sw-1", rx=1000000, tx=1000000, max_rx=1000000,
                                                max_tx=1000000, lldp=True)], rate=1000000, upstream=False, lldp=True),
            v87_lan("b-l2", "LAN:2", BOX, [lk("l-nas", "LAN", "n-box", "n-nas", "b-l2", "nas-i", rx=100000, tx=100000, max_rx=100000, max_tx=100000)],
                    rate=100000, upstream=False),
            v87_lan("b-l3", "LAN:3", BOX, [], detected=False, upstream=False),
            v87_lan("b-l4", "LAN:4", BOX, [], detected=None, upstream=None),
            v87_wlan("b-5g", "AP:5G:0", BOX, [lk("l-rep", "WLAN", "n-box", "n-rep", "b-5g", "rep-s", rx=700000, tx=866000, max_rx=1200000,
                                                max_tx=1200000, rcpi_1=sig(-61), rcpi_2=sig(-64), rsni=80)], channel=100, ssid="Home"),
            v87_wlan("b-2g", "AP:2G:0", BOX, [lk("l-tab", "WLAN", "n-box", "n-tab", "b-2g", "tab-i", rx=86000, tx=130000, max_rx=144000,
                                                max_tx=144000, rcpi_1=sig(V87_TABLET_DBM), rcpi_2=sig(-60))],
                     channel=6, width="20 MHz", util=41, ssid="Home", anpi=rcpi(-88)),
            v87_wlan("b-guest", "AP:2G:1", BOX, opmode="AP_GUEST", ssid="Guests", channel=6, width="20 MHz", util=41)]),
        v87_node("n-rep", "Repeater upstairs", REPEATER, "192.168.178.2", "slave", "FRITZ!Repeater 6000", "154.07.57-99999", [
            v87_wlan("rep-s", "STA:5G:0", REPEATER, opmode="STATION", ssid="Home"),
            v87_lan("rep-l1", "LAN:1", REPEATER, [], detected=False, upstream=False, blocked=blocked),
            v87_wlan("rep-2g", "AP:2G:0", REPEATER, [lk("l-phone", "WLAN", "n-rep", "n-phone", "rep-2g", "phone-i", rx=40000, tx=65000,
                                                       max_rx=72000, max_tx=72000, rcpi_1=sig(V87_PHONE_DBM), rcpi_2=sig(-70))],
                     channel=1, width="20 MHz", util=12, ssid="Home", anpi=255)]),
        v87_node("n-sw", "Sample switch", SWITCH, "192.168.178.3", "unknown", "Sample switch", "1.0", [
            v87_lan("sw-1", "LAN:1", SWITCH, [], upstream=True, lldp=True),
            v87_lan("sw-2", "LAN:2", SWITCH, [lk("l-media", "LAN", "n-sw", "n-media", "sw-2", "media-i", rx=1000000, tx=1000000,
                                                  max_rx=1000000, max_tx=1000000)], rate=1000000, upstream=False)], **switch_extra),
        v87_node("n-nas", "NAS", NAS, "192.168.178.20", ifaces=[v87_lan("nas-i", "LAN:1", NAS)]),
        v87_node("n-media", "Media player", MEDIA, "192.168.178.40", ifaces=[v87_lan("media-i", "LAN:1", MEDIA)]),
        v87_node("n-tab", "Kitchen tablet", TABLET, "192.168.178.52", ifaces=[v87_wlan("tab-i", "STA:2G:0", TABLET, opmode="STATION")]),
        v87_node("n-phone", "Phone", PHONE, "192.168.178.53", ifaces=[v87_wlan("phone-i", "STA:2G:0", PHONE, opmode="STATION")]),
    ]
    return {"schema_version": "8.7", "nodes": nodes}


def mesh_doc_v10() -> dict:
    """An old schema version: no rates, no power readings, no LAN port details, no LLDP, no radio details - only the tree."""
    def node(uid, name, mac_, ip, role="unknown", ifaces=(), **kw):
        n = {"uid": uid, "device_name": name, "device_mac_address": mac_, "ip_address": ip, "is_meshed": role != "unknown", "mesh_role": role,
             "node_interfaces": [dict(i) for i in ifaces]}
        n.update(kw)
        return n

    return {"schema_version": "1.0", "nodes": [
        node("n-box", "fritz.box", BOX, BOX_IP, "master", [
            {"uid": "b-l2", "name": "LAN:2", "type": "LAN", "mac_address": BOX, "node_links": [
                {"uid": "l-nas", "type": "LAN", "state": "CONNECTED", "node_1_uid": "n-box", "node_2_uid": "n-nas",
                 "node_interface_1_uid": "b-l2", "node_interface_2_uid": "nas-i"}]},
            {"uid": "b-5g", "name": "AP:5G:0", "type": "WLAN", "mac_address": BOX, "node_links": [
                {"uid": "l-rep", "type": "WLAN", "state": "CONNECTED", "node_1_uid": "n-box", "node_2_uid": "n-rep",
                 "node_interface_1_uid": "b-5g", "node_interface_2_uid": "rep-s"}]}],
             device_model="FRITZ!Box 7590", device_firmware_version="154.06.92"),
        node("n-rep", "Repeater upstairs", REPEATER, "192.168.178.2", "slave", [{"uid": "rep-s", "name": "STA:5G:0", "type": "WLAN", "mac_address": REPEATER}],
             device_model="FRITZ!Repeater 6000", device_firmware_version="7.57"),
        node("n-nas", "NAS", NAS, "192.168.178.20", ifaces=[{"uid": "nas-i", "name": "LAN:1", "type": "LAN", "mac_address": NAS}])]}


def hostlist_xml_v87(updates=()) -> bytes:
    """The host list of the v8.7 sample; ``updates`` = hardware addresses the box offers a new firmware for."""
    hosts = [(REPEATER, "192.168.178.2", "Repeater upstairs", "802.11", 0, True), (SWITCH, "192.168.178.3", "Sample switch", "Ethernet", 1, True),
             (NAS, "192.168.178.20", "NAS", "Ethernet", 2, True), (MEDIA, "192.168.178.40", "Media player", "Ethernet", 1, True),
             (TABLET, "192.168.178.52", "Kitchen tablet", "802.11", 0, True), (PHONE, "192.168.178.53", "Phone", "802.11", 0, True)]
    xml = hostlist_xml(hosts).decode("utf-8")
    for m in updates:
        i = xml.index(m)
        j = xml.index("<X_AVM-DE_UpdateAvailable>0<", i)
        xml = xml[:j] + "<X_AVM-DE_UpdateAvailable>1<" + xml[j + len("<X_AVM-DE_UpdateAvailable>0<"):]
    return xml.encode("utf-8")
