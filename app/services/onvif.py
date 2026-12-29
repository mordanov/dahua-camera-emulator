"""ONVIF Device/Media subset as SOAP 1.2. Not certified; see docs/configuration.md."""

import ipaddress
from collections.abc import Callable
from datetime import UTC, datetime
from xml.sax.saxutils import escape

from app.config import Settings
from app.services import identity

NS = {
    "s": "http://www.w3.org/2003/05/soap-envelope",
    "tds": "http://www.onvif.org/ver10/device/wsdl",
    "trt": "http://www.onvif.org/ver10/media/wsdl",
    "tt": "http://www.onvif.org/ver10/schema",
    "ter": "http://www.onvif.org/ver10/error",
}
PROFILES = {"Profile_Main": 0, "Profile_Sub": 1}
OPEN_OPS = {"GetSystemDateAndTime"}  # ONVIF lets clients read the clock before they authenticate


class SoapError(Exception):
    def __init__(self, subcode: str, reason: str) -> None:
        super().__init__(subcode)
        self.subcode, self.reason = subcode, reason


def envelope(body: str) -> str:
    decl = " ".join(f'xmlns:{k}="{v}"' for k, v in NS.items())
    head = '<?xml version="1.0" encoding="UTF-8"?>'
    return f"{head}<s:Envelope {decl}><s:Body>{body}</s:Body></s:Envelope>"


def fault(subcode: str, reason: str) -> str:
    return envelope(
        "<s:SoapError><s:Code><s:Value>s:Sender</s:Value>"
        f"<s:Subcode><s:Value>{subcode}</s:Value></s:Subcode></s:Code>"
        f'<s:Reason><s:Text xml:lang="en">{escape(reason)}</s:Text></s:Reason></s:SoapError>'
    )


def _stream(s: Settings, i: int) -> tuple[int, int, int, int, str]:
    if i == 0:
        return s.main_width, s.main_height, s.main_fps, s.main_bitrate, s.main_codec
    return s.sub_width, s.sub_height, s.sub_fps, s.sub_bitrate, s.sub_codec


def _device_url(s: Settings) -> str:
    return f"{identity.http_base(s)}/onvif/device_service"


def _media_url(s: Settings) -> str:
    return f"{identity.http_base(s)}/onvif/media_service"


def _encoder(s: Settings, i: int, tag: str) -> str:
    w, h, fps, kbps, codec = _stream(s, i)
    enc = "H264" if codec == "h264" else "H265"
    name = ("Main", "Sub")[i]
    return (
        f'<{tag} token="VideoEncoder_{name}"><tt:Name>VideoEncoder_{name}</tt:Name>'
        "<tt:UseCount>1</tt:UseCount>"
        f"<tt:Encoding>{enc}</tt:Encoding>"
        f"<tt:Resolution><tt:Width>{w}</tt:Width><tt:Height>{h}</tt:Height></tt:Resolution>"
        "<tt:Quality>5</tt:Quality>"
        f"<tt:RateControl><tt:FrameRateLimit>{fps}</tt:FrameRateLimit>"
        f"<tt:EncodingInterval>1</tt:EncodingInterval><tt:BitrateLimit>{kbps}</tt:BitrateLimit>"
        "</tt:RateControl></" + tag + ">"
    )


def _source_cfg(s: Settings) -> str:
    return (
        '<tt:VideoSourceConfiguration token="VideoSourceConfig">'
        "<tt:Name>VideoSourceConfig</tt:Name>"
        "<tt:UseCount>2</tt:UseCount><tt:SourceToken>VideoSource_1</tt:SourceToken>"
        f'<tt:Bounds x="0" y="0" width="{s.main_width}" height="{s.main_height}"/>'
        "</tt:VideoSourceConfiguration>"
    )


# ---- Device service -------------------------------------------------------------------


def get_device_information(s: Settings, _: str) -> str:
    return (
        "<tds:GetDeviceInformationResponse><tds:Manufacturer>Dahua</tds:Manufacturer>"
        f"<tds:Model>{escape(s.camera_model)}</tds:Model>"
        f"<tds:FirmwareVersion>{escape(s.camera_firmware)}</tds:FirmwareVersion>"
        f"<tds:SerialNumber>{escape(s.camera_serial)}</tds:SerialNumber>"
        f"<tds:HardwareId>{escape(s.camera_model)}</tds:HardwareId>"
        "</tds:GetDeviceInformationResponse>"
    )


def get_capabilities(s: Settings, _: str) -> str:
    return (
        "<tds:GetCapabilitiesResponse><tds:Capabilities>"
        f"<tt:Device><tt:XAddr>{_device_url(s)}</tt:XAddr></tt:Device>"
        f"<tt:Media><tt:XAddr>{_media_url(s)}</tt:XAddr>"
        "<tt:StreamingCapabilities><tt:RTPMulticast>false</tt:RTPMulticast>"
        "<tt:RTP_TCP>true</tt:RTP_TCP><tt:RTP_RTSP_TCP>true</tt:RTP_RTSP_TCP>"
        "</tt:StreamingCapabilities></tt:Media>"
        "</tds:Capabilities></tds:GetCapabilitiesResponse>"
    )


def get_services(s: Settings, _: str) -> str:
    def svc(ns: str, url: str) -> str:
        return (
            f"<tds:Service><tds:Namespace>{ns}</tds:Namespace><tds:XAddr>{url}</tds:XAddr>"
            "<tds:Version><tt:Major>2</tt:Major><tt:Minor>0</tt:Minor></tds:Version></tds:Service>"
        )

    return (
        "<tds:GetServicesResponse>"
        + svc(NS["tds"], _device_url(s))
        + svc(NS["trt"], _media_url(s))
        + "</tds:GetServicesResponse>"
    )


def get_system_date_and_time(s: Settings, _: str) -> str:
    n = datetime.now(UTC)
    return (
        "<tds:GetSystemDateAndTimeResponse><tds:SystemDateAndTime>"
        "<tt:DateTimeType>Manual</tt:DateTimeType><tt:DaylightSavings>false</tt:DaylightSavings>"
        f"<tt:TimeZone><tt:TZ>{escape(s.camera_timezone)}</tt:TZ></tt:TimeZone>"
        f"<tt:UTCDateTime><tt:Time><tt:Hour>{n.hour}</tt:Hour><tt:Minute>{n.minute}</tt:Minute>"
        f"<tt:Second>{n.second}</tt:Second></tt:Time><tt:Date><tt:Year>{n.year}</tt:Year>"
        f"<tt:Month>{n.month}</tt:Month><tt:Day>{n.day}</tt:Day></tt:Date></tt:UTCDateTime>"
        "</tds:SystemDateAndTime></tds:GetSystemDateAndTimeResponse>"
    )


def get_hostname(s: Settings, _: str) -> str:
    return (
        "<tds:GetHostnameResponse><tds:HostnameInformation><tt:FromDHCP>false</tt:FromDHCP>"
        f"<tt:Name>{escape(s.camera_name)}</tt:Name></tds:HostnameInformation></tds:GetHostnameResponse>"
    )


def get_network_interfaces(s: Settings, _: str) -> str:
    prefix = ipaddress.IPv4Network(f"0.0.0.0/{s.camera_netmask}", strict=False).prefixlen
    return (
        "<tds:GetNetworkInterfacesResponse>"
        '<tds:NetworkInterfaces token="eth0"><tt:Enabled>true</tt:Enabled>'
        f"<tt:Info><tt:Name>eth0</tt:Name><tt:HwAddress>{s.camera_mac.lower()}</tt:HwAddress></tt:Info>"
        "<tt:IPv4><tt:Enabled>true</tt:Enabled><tt:Config><tt:Manual>"
        f"<tt:Address>{identity.advertised_ip(s)}</tt:Address><tt:PrefixLength>{prefix}</tt:PrefixLength>"
        "</tt:Manual><tt:DHCP>false</tt:DHCP></tt:Config></tt:IPv4>"
        "</tds:NetworkInterfaces></tds:GetNetworkInterfacesResponse>"
    )


# ---- Media service --------------------------------------------------------------------


def get_profiles(s: Settings, _: str) -> str:
    out = ""
    for token, i in PROFILES.items():
        out += (
            f'<trt:Profiles fixed="true" token="{token}"><tt:Name>{token}</tt:Name>'
            + _source_cfg(s)
            + _encoder(s, i, "tt:VideoEncoderConfiguration")
            + "</trt:Profiles>"
        )
    return f"<trt:GetProfilesResponse>{out}</trt:GetProfilesResponse>"


def _profile_index(token: str) -> int:
    if token not in PROFILES:
        raise SoapError("ter:NoProfile", "The requested profile token does not exist")
    return PROFILES[token]


def get_stream_uri(s: Settings, token: str) -> str:
    url = identity.rtsp_url(s, _profile_index(token))
    return (
        f"<trt:GetStreamUriResponse><trt:MediaUri><tt:Uri>{escape(url)}</tt:Uri>"
        "<tt:InvalidAfterConnect>false</tt:InvalidAfterConnect><tt:InvalidAfterReboot>false"
        "</tt:InvalidAfterReboot><tt:Timeout>PT0S</tt:Timeout></trt:MediaUri></trt:GetStreamUriResponse>"
    )


def get_snapshot_uri(s: Settings, token: str) -> str:
    _profile_index(token)
    return (
        f"<trt:GetSnapshotUriResponse><trt:MediaUri><tt:Uri>{escape(identity.snapshot_url(s))}</tt:Uri>"
        "<tt:InvalidAfterConnect>false</tt:InvalidAfterConnect><tt:InvalidAfterReboot>false"
        "</tt:InvalidAfterReboot><tt:Timeout>PT0S</tt:Timeout></trt:MediaUri></trt:GetSnapshotUriResponse>"
    )


def get_video_sources(s: Settings, _: str) -> str:
    return (
        '<trt:GetVideoSourcesResponse><trt:VideoSources token="VideoSource_1">'
        f"<tt:Framerate>{s.main_fps}</tt:Framerate><tt:Resolution><tt:Width>{s.main_width}</tt:Width>"
        f"<tt:Height>{s.main_height}</tt:Height></tt:Resolution></trt:VideoSources>"
        "</trt:GetVideoSourcesResponse>"
    )


def get_video_encoder_configurations(s: Settings, _: str) -> str:
    return (
        "<trt:GetVideoEncoderConfigurationsResponse>"
        + "".join(_encoder(s, i, "trt:Configurations") for i in (0, 1))
        + "</trt:GetVideoEncoderConfigurationsResponse>"
    )


Handler = Callable[[Settings, str], str]
DEVICE_OPS: dict[str, Handler] = {
    "GetDeviceInformation": get_device_information,
    "GetCapabilities": get_capabilities,
    "GetServices": get_services,
    "GetSystemDateAndTime": get_system_date_and_time,
    "GetHostname": get_hostname,
    "GetNetworkInterfaces": get_network_interfaces,
}
MEDIA_OPS: dict[str, Handler] = {
    "GetProfiles": get_profiles,
    "GetStreamUri": get_stream_uri,
    "GetSnapshotUri": get_snapshot_uri,
    "GetVideoSources": get_video_sources,
    "GetVideoEncoderConfigurations": get_video_encoder_configurations,
}


def dispatch(ops: dict[str, Handler], op: str, s: Settings, token: str) -> str:
    handler = ops.get(op)
    if handler is None:
        raise SoapError("ter:ActionNotSupported", f"Operation {op} is not supported")
    return envelope(handler(s, token))
