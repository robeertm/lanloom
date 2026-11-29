"""Output of the status script for a sample modem, in the shape ``mmcli -J`` prints it. Every value is made up: the cell
and tracking area are not from any real network, the operator is invented, the identities are zeros."""
import copy

USER = "lanloom"
PASSWORD = "Sup3r-secret-pw-for-tests"
SID = "0123456789abcdef0123456789abcdef"
IMEI = "000000000000000"
IMSI = "001010000000000"
ICCID = "00000000000000000000"
NUMBER = "+000000000000"

# cid 00ABCD12 = 11257106: base station 0xABCD = 43981, sector 0x12 = 18; tac 1234 (hex) = 4660
ECI = 0x00ABCD12


def doc() -> dict:
    return {
        "info": {"modem": {
            "3gpp": {"enabled-locks": ["fixed-dialing"], "imei": IMEI, "operator-code": "00101", "operator-name": "example.net",
                     "packet-service-state": "attached", "registration-state": "home", "eps": {"ue-mode-operation": "ps-1"}},
            "generic": {
                "access-technologies": ["lte", "5gnr"], "current-bands": ["eutran-20", "eutran-3", "eutran-1", "ngran-78"],
                "device-identifier": "0000000000000000000000000000000000000000", "equipment-identifier": IMEI,
                "manufacturer": "Example", "model": "MODEM-TEST", "revision": "TEST.01.002", "own-numbers": [NUMBER],
                "signal-quality": {"recent": "yes", "value": "74"}, "sim": "/org/freedesktop/ModemManager1/SIM/0",
                "state": "connected", "power-state": "on", "primary-port": "cdc-wdm0"}}},
        "signal": {"modem": {"signal": {
            "lte": {"error-rate": "--", "rsrp": "-96.00", "rsrq": "-11.00", "rssi": "-66.00", "snr": "9.00"},
            "5g": {"error-rate": "--", "rsrp": "-95.00", "rsrq": "-10.00", "snr": "14.00"},
            "gsm": {"rssi": "--"}, "umts": {"ecio": "--", "rscp": "--", "rssi": "--"}, "refresh": {"rate": "30"}}}},
        "location": {"modem": {"location": {"3gpp": {"cid": "00ABCD12", "lac": "--", "mcc": "001", "mnc": "01", "tac": "1234"}}}},
    }


def doc_copy() -> dict:
    return copy.deepcopy(doc())
