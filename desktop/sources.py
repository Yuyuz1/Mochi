"""Local place matching and current weather."""
import csv
from datetime import datetime
import gzip
import json
import math
from pathlib import Path
import subprocess
from urllib.parse import urlencode
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
CREATE_HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def utc_offset():
    return int(datetime.now().astimezone().utcoffset().total_seconds() // 60)


def get_json(url, **args):
    with urlopen(url + '?' + urlencode(args), timeout=8) as r:
        return json.loads(r.read(1000000))


class LocationError(ValueError):
    """Safe, user-facing message. Do not include position data or network responses."""


def nearest_city(lat, lon):
    """Match the nearest gazetteer point locally. Only the city centre leaves the PC."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise LocationError('定位坐标无效')
    best = None
    limit = math.sin(120 / (2 * 6371)) ** 2  # Refuse matches farther than 120 km.
    cos_lat = math.cos(math.radians(lat))
    with gzip.open(HERE / 'cities.csv.gz', 'rt', encoding='utf-8', newline='') as f:
        for row in csv.reader(f):
            y = float(row[0])
            if abs(y - lat) > 1.1:
                continue
            x = float(row[1])
            hav = (math.sin(math.radians(y - lat) / 2)**2 +
                   cos_lat * math.cos(math.radians(y)) * math.sin(math.radians(x - lon) / 2)**2)
            if hav < limit:
                limit = hav
                best = (row[2], float(row[3]), float(row[4])) if len(row) == 5 else (row[2], y, x)
    if best is None:
        raise LocationError('附近没有可匹配的城市')
    return best


# PowerShell 5.1 hosts the built-in .NET Framework sensor. No policy or OS settings
# are changed. Ask only when the desktop user explicitly saves Windows mode.
_LOCATION_QUERY = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Device
$watch = [System.Device.Location.GeoCoordinateWatcher]::new()
try {
    # A successful start only means the service is running. On a cold start
    # a usable position often arrives a little after the initial NoData event.
    $timer = [Diagnostics.Stopwatch]::StartNew()
    $null = $watch.TryStart($false, [TimeSpan]::FromSeconds(4))
    do {
        if ($watch.Permission -eq 'Denied') { Write-Output 'denied'; exit }
        $fix = $watch.Position
        if ($watch.Status -eq 'Ready' -and -not $fix.Location.IsUnknown -and
            ([DateTimeOffset]::UtcNow - $fix.Timestamp).TotalMinutes -le 30 -and
            $fix.Location.HorizontalAccuracy -le 50000) { break }
        if ($timer.Elapsed.TotalSeconds -ge 11) { Write-Output 'missing'; exit }
        Start-Sleep -Milliseconds 250
    } while ($true)
    [string]::Format([Globalization.CultureInfo]::InvariantCulture, '{0},{1}',
        $fix.Location.Latitude, $fix.Location.Longitude)
} finally {
    $watch.Stop()
    $watch.Dispose()
}
"""


def windows_position():
    try:
        reply = subprocess.check_output(
            ['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', _LOCATION_QUERY],
            timeout=15, stderr=subprocess.DEVNULL, creationflags=CREATE_HIDDEN
        ).decode('ascii').strip()
        if reply == 'denied':
            raise LocationError('Windows 未授权定位')
        if reply == 'missing':
            raise LocationError('Windows 暂无可靠位置')
        lat, lon = map(float, reply.split(','))
        return lat, lon
    except LocationError:
        raise
    except (OSError, subprocess.SubprocessError, ValueError):
        raise LocationError('Windows 定位不可用') from None


def locate(source):
    """IP and Windows are independent, explicit choices. No automatic IP fallback."""
    try:
        if source == 'windows':
            lat, lon = windows_position()
        elif source == 'ip':
            data = get_json('https://ipwho.is/', fields='success,latitude,longitude')
            if data.get('success') is not True:
                raise LocationError('IP 粗定位暂不可用')
            lat, lon = float(data['latitude']), float(data['longitude'])
        else:
            raise LocationError('请选择定位方式')
        return nearest_city(lat, lon)
    except LocationError:
        raise
    except (OSError, EOFError, KeyError, AttributeError, ValueError, TypeError):
        raise LocationError('IP 粗定位暂不可用' if source == 'ip' else '无法匹配城市') from None


def city_label(name, query):
    # A manually entered coordinate pair is not a display name.
    if ',' in query and name == query:
        return ''
    short = name.split(' · ')[0]
    if any('\u4e00' <= ch <= '\u9fff' for ch in query) and not any('\u4e00' <= ch <= '\u9fff' for ch in short):
        short = query
    return short.removesuffix('市')


def lookup(city):
    # Accept coordinates as well, so users can disambiguate locations without geocoding.
    if ',' in city:
        try:
            lat, lon = map(float, city.split(','))
        except ValueError:
            pass
        else:
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return city, lat, lon
            raise ValueError('坐标超出范围')
    found = get_json('https://geocoding-api.open-meteo.com/v1/search', name=city, count=1, language='zh')
    if not found.get('results'):
        raise ValueError('没有匹配的城市，请尝试拼音或经纬度')
    best = found['results'][0]
    return ' · '.join(dict.fromkeys(best[k] for k in ('name','admin1','country') if best.get(k))), best['latitude'], best['longitude']


def weather(lat, lon):
    info = get_json('https://api.open-meteo.com/v1/forecast', latitude=lat, longitude=lon,
                    current='temperature_2m,weather_code', temperature_unit='celsius')['current']
    temp, code = round(float(info['temperature_2m']) * 10), int(info['weather_code'])
    if not (-1000 <= temp <= 800 and 0 <= code <= 99):
        raise ValueError('天气数据不可用')
    return temp, code
