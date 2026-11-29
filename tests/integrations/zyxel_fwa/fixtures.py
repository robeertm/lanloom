"""Pages of a sample fixed-wireless router as its data layer gives them. Every value is made up: the cell identity, tracking
area and physical cell ids are not from any real network, the operator is invented."""
import copy

USER = "lanloom"
PASSWORD = "Sup3r-secret-pw-for-tests"
SESSION_KEY = "k-1234567890abcdef"

# ECI 0x00ABCD12 = 11257106: base station 0xABCD = 43981, sector 0x12 = 18
ECI = 0x00ABCD12


def pages() -> dict:
    return {
        "cellwan_status": [{
            "INTF_Status": "Up", "INTF_Current_Access_Technology": "NR5G-NSA", "INTF_Network_In_Use": "Current_example.net_NR5G-NSA_00101",
            "INTF_Cell_ID": ECI, "INTF_TAC": 4660, "INTF_PhyCell_ID": 101, "INTF_RFCN": 6300, "INTF_Current_Band": "B20",
            "INTF_Downlink_Bandwidth": "10MHz", "INTF_Uplink_Bandwidth": "10MHz",
            "INTF_RSRP": -96, "INTF_RSRQ": -11, "INTF_SINR": 9, "INTF_RSSI": -66, "INTF_CQI": 9,
            "SCC_Info": [
                {"Enable": True, "Band": "B3", "RFCN": 1300, "PhysicalCellID": 202, "RSRP": -101, "RSRQ": -13, "SINR": 7, "RSSI": -70,
                 "DownlinkBandwidth": "20MHz", "UplinkBandwidth": "20MHz", "CQI": 8},
                {"Enable": False, "Band": "B7"},
                {"Enable": True, "Band": "B1", "RFCN": 100, "PhysicalCellID": 303, "RSRP": -128, "RSRQ": -128, "SINR": 0, "RSSI": -128,
                 "DownlinkBandwidth": "10MHz", "UplinkBandwidth": "", "CQI": 0},
            ],
            "NSA_Enable": True, "NSA_Band": "78", "NSA_RFCN": 633334, "NSA_PhyCellID": 404, "NSA_RSRP": -95, "NSA_RSRQ": -10,
            "NSA_SINR": 14, "NSA_RSSI": -128, "NSA_DownlinkBandwidth": "80MHz", "NSA_CQI": 0,
            "INTF_IMEI": "000000000000000", "INTF_IMSI": "001010000000000", "INTF_ICCID": "00000000000000000000",
        }],
        "cardpage_status": [{
            "DeviceInfo": {"ModelName": "FWA-TEST", "SoftwareVersion": "V1.00(TEST.0)C0"},
            "WanLanInfo": [{"LinkType": "ETH", "Status": "Up", "X_ZYXEL_IfName": "eth0"},
                           {"LinkType": "CELL", "Status": "Up", "X_ZYXEL_IfName": "ppp0"}],
        }],
        "Traffic_Status": [{
            "ipIface": [{"X_ZYXEL_IfName": "eth0", "X_ZYXEL_UpTime": 5}, {"X_ZYXEL_IfName": "ppp0", "X_ZYXEL_UpTime": 86400}],
            "ipIfaceSt": [{"BytesReceived": 1, "BytesSent": 2}, {"BytesReceived": 123456789, "BytesSent": 2345678}],
        }],
    }


def pages_copy() -> dict:
    return copy.deepcopy(pages())
