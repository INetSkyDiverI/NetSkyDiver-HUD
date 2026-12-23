# NetSkyDiver HUD

A stunning glassmorphism desktop HUD widget for Linux (XFCE/GTK3), displaying system monitoring, weather, and RSS news feeds.

![NetSkyDiver HUD Screenshot](screenshots/hud-screenshot.png)

## Features

- **Glassmorphism Design**: Beautiful translucent glass effect with animated borders
- **System Monitoring**:
  - CPU usage with dynamic color-coded semicircle gauges per core
  - RAM usage with visual bar
  - Disk space monitoring
  - CPU temperature and frequency
  - System uptime
- **Network Monitoring**:
  - Real-time TX/RX speed graph
  - Upload (red) / Download (green) indicators
  - Interface auto-detection
- **Weather Integration**:
  - Current weather conditions via Open-Meteo API
  - 3-day forecast
  - Customizable location
- **News Feed**:
  - RSS news reader with 4 color-coded badges (Violet, Green, Orange, Pink)
  - Clickable headlines
  - Auto-refresh
- **Panel Colors**:
  - Each panel has unique colored borders
  - System Health: Teal
  - Main Panel: Violet
  - Network: Green
  - Arc Scale: Amber
  - Forecast: Blue
  - News: Magenta

## Requirements

- Python 3.8+
- GTK 3.0
- PyCairo
- psutil
- XFCE4 (or other compositing window manager)

## Installation

```bash
# Install dependencies (Debian/Ubuntu)
sudo apt install python3-gi python3-cairo python3-psutil gir1.2-gtk-3.0

# Clone repository
git clone https://github.com/INetSkyDiverI/NetSkyDiver-HUD.git
cd NetSkyDiver-HUD

# Create installation directory
mkdir -p ~/.local/share/netskydiver-dashboard

# Copy files
cp dashboard.py ~/.local/share/netskydiver-dashboard/
cp "NetSkyDiver HUD.desktop" ~/.local/share/applications/

# Run
python3 ~/.local/share/netskydiver-dashboard/dashboard.py
```

## Configuration

Settings are stored in `~/.config/netskydiver-dashboard/settings.json`:

```json
{
  "city": "Your City",
  "latitude": 41.2873,
  "longitude": 13.2360,
  "rss": "https://www.ansa.it/sito/notizie/topnews/topnews_rss.xml",
  "news_source": "ANSA",
  "refresh_minutes": 10
}
```

## Usage

- **Drag**: Click and drag anywhere to move the HUD
- **News Panel**: Hover to reveal, click headlines to open in browser
- **Refresh**: Click refresh button to update weather and news
- **Close**: Click X button to close

## Custom Font

For best appearance, install the "NetSkyDiver Mono" font, or the HUD will fall back to system monospace.

## License

MIT License

## Author

**NetSkyDiver** - [GitHub](https://github.com/INetSkyDiverI)

---

Made with Cairo, GTK3, and Python
