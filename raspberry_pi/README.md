# 🍓 NotePulse – Raspberry Pi IoT Hardware Station

This module connects a **Raspberry Pi** as an **IoT Telemetry & Physical Actuator Node** to your laptop-based NotePulse AI Brain over local WiFi/LAN.

---

## 🏛️ System Architecture

```mermaid
flowchart LR
    subgraph Laptop ["💻 Laptop (ML Brain & Audio Processing)"]
        A["SensorTile / PC Mic"] --> B["Dual-Engine Pitch Tracker\n(SVM + Sub-Hertz Autocorrelation)"]
        B --> C["WebSocket Server\n(ws://0.0.0.0:8765)"]
        C --> D["Cyberpunk Web Dashboard\n(Browser)"]
    end

    subgraph RaspberryPi ["🍓 Raspberry Pi (Physical IoT Station)"]
        E["pi_client.py\n(WebSocket Client)"]
        E --> F["Live Cyberpunk Terminal HUD"]
        E --> G["Physical LEDs (GPIO)\n🟢 In-Tune | 🔵 Flat | 🔴 Sharp"]
        E --> H["0.96\" I2C OLED Display (SSD1306)"]
    end

    C -- "WiFi / LAN Telemetry Stream" --> E
```

---

## 🔌 Hardware Wiring Diagram (Raspberry Pi GPIO)

### 1. Simple 3-LED Pitch Tuner (Recommended)
Connect standard 5mm LEDs (with 220Ω - 330Ω current limiting resistors):

| Component | Function | Raspberry Pi Pin (BCM) | Physical Pin |
| :--- | :--- | :--- | :--- |
| 🟢 **Green LED** | In-Tune ($\le \pm 10$ cents) | **GPIO 17** | Pin 11 |
| 🔵 **Blue LED** | Flat ($< -10$ cents) | **GPIO 27** | Pin 13 |
| 🔴 **Red LED** | Sharp ($> +10$ cents) | **GPIO 22** | Pin 15 |
| ⚡ **Resistors** | 220Ω to 330Ω | Between LED cathode (-) | **GND (Pin 6 or 9)** |

### 2. Optional 0.96" I2C OLED Display (SSD1306)
| OLED Pin | Raspberry Pi Pin | Physical Pin |
| :--- | :--- | :--- |
| **VCC** | 3.3V Power | Pin 1 |
| **GND** | Ground | Pin 9 |
| **SCL** | GPIO 3 (I2C SCL) | Pin 5 |
| **SDA** | GPIO 2 (I2C SDA) | Pin 3 |

---

## 🚀 Quickstart Step-by-Step

### Step 1: Find your Laptop's Local IP Address
On your **Windows laptop**, open PowerShell or Command Prompt and run:
```powershell
ipconfig
```
Look for **IPv4 Address** under your active Wi-Fi adapter (e.g., `192.168.1.50`).

### Step 2: Start NotePulse on your Laptop
Run the NotePulse server on your laptop (ensure both Laptop and Pi are on the same Wi-Fi):
```powershell
# In real sensor mode (with SensorTile connected to laptop):
python backend/server.py --real

# OR in mock simulation mode:
python backend/server.py --mock
```

### Step 3: Run the Client on your Raspberry Pi
1. Transfer the `raspberry_pi/` folder to your Raspberry Pi, or clone your repo on the Pi.
2. Install the lightweight requirements:
```bash
cd notepulse/raspberry_pi
pip install -r requirements.txt
```
3. Run the client pointing to your laptop's IP:
```bash
python pi_client.py --host 192.168.1.50
```
*(Replace `192.168.1.50` with your actual laptop IPv4 address)*

---

## 💡 Flags & Options

- **Terminal HUD Only** (No hardware / LEDs needed):
  ```bash
  python pi_client.py --host 192.168.1.50 --no-gpio --no-oled
  ```
- **Custom Port**:
  ```bash
  python pi_client.py --host 192.168.1.50 --port 8765
  ```

---

## 🎓 Extra Credit Talking Points for Evaluators / Judges

1. **Distributed IoT Architecture**: Separates high-throughput ML computation (edge server on laptop) from physical edge actuation (Raspberry Pi IoT node).
2. **Low-Latency Telemetry**: Real-time asynchronous WebSocket streaming over WiFi.
3. **Multi-Modal Feedback**: Simultaneous visual web dashboard, terminal HUD, physical LED color-deviation cues, and hardware I2C display.
