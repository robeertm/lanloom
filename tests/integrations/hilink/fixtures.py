"""Pages of a sample mobile router with an XML web interface. Every value is made up: the cell identity, tracking area and
physical cell ids are not from any real network, the operator is invented."""
import copy

USER = "lanloom"
PASSWORD = "Sup3r-secret-pw-for-tests"
SESSION = "SessionID=sess-0123456789abcdef"

ECI = 0x00ABCD12                       # base station 0xABCD = 43981, sector 0x12 = 18

SIGNAL = {"pci": "101", "cell_id": str(ECI), "rsrq": "-11dB", "rsrp": "-96dBm", "rssi": "-66dBm", "sinr": "9dB", "band": "20",
          "dlbandwidth": "10MHz", "ulbandwidth": "10MHz", "tac": "4660", "plmn": "00101", "mode": "LTE", "earfcn": "DL:6300 UL:24300"}
STATUS = {"CurrentNetworkType": "19", "ConnectionStatus": "901", "SignalIcon": "4", "RoamingStatus": "0"}
PLMN = {"FullName": "example.net", "ShortName": "example", "Numeric": "00101"}
TRAFFIC = {"CurrentConnectTime": "86400", "CurrentDownload": "123456789", "CurrentUpload": "2345678", "CurrentDownloadRate": "1000",
           "CurrentUploadRate": "250"}
INFO = {"DeviceName": "STICK-TEST", "SoftwareVersion": "1.00.0.TEST", "Imei": "000000000000000", "Imsi": "001010000000000",
        "Iccid": "00000000000000000000", "Msisdn": "+0000000000", "SerialNumber": "SN00000000"}


def pages() -> dict:
    return copy.deepcopy({"/api/device/signal": SIGNAL, "/api/monitoring/status": STATUS, "/api/net/current-plmn": PLMN,
                          "/api/monitoring/traffic-statistics": TRAFFIC, "/api/device/information": INFO})


def xml_of(fields: dict) -> str:
    from xml.sax.saxutils import escape
    return '<?xml version="1.0" encoding="UTF-8"?><response>%s</response>' % "".join(
        "<%s>%s</%s>" % (k, escape(str(v)), k) for k, v in fields.items())


def error_xml(code) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?><error><code>%s</code><message></message></error>' % code
