# QuantBook-Bot 🚀

QuantBook-Bot is an automated, high-frequency quantitative trading and market analytics engine. It processes live Level 2 (L2) order book depth and multi-timeframe candle data from Binance to evaluate support/resistance zones, RSI divergences, and order book liquidity walls, issuing real-time trade signals via Telegram.

---

## 🏗️ System Architecture & Design

The bot is built with a modular, asynchronous architecture designed for low-latency scanning and headless cloud operation:

* **Data Streaming:** Connects to Binance via `ccxt` WebSockets to stream real-time L2 order book depth and raw candle data.
* **Analytical Pipeline:**
  * Multi-timeframe trend evaluation (4h Macro, 30m Shift, 5m Alert).
  * Dynamic Support/Resistance (S/R) engine.
  * RSI divergence tracking.
  * L2 order book bid/ask volume wall verification.
* **Risk & Execution Management:** Evaluates dry-run / paper trading parameters, account balance bounds, and risk-reward ratios prior to signal generation.
* **Alert System:** Asynchronous notification dispatcher powered by `python-telegram-bot`.

---

## ☁️ Cloud Infrastructure & Deployment

The production instance is hosted on **AWS EC2 (Ubuntu 24.04 LTS)** to ensure continuous 24/7 scanning without relying on local PC uptime.

### Why Ubuntu / Linux for Production?
* **Resource Efficiency:** Minimal memory footprint compared to Windows GUI environments.
* **Daemon Reliability:** Native system service management (`systemd`) handles background persistence, process auto-restarts, and crash recovery.
* **Headless Management:** Enables direct development and log inspection via VS Code Remote-SSH.

---

## 🔧 Installation & AWS Setup Guide

### 1. System Package & Virtual Environment Setup
```bash
# Update server and install build dependencies
sudo apt update && sudo apt upgrade -y
sudo apt install -y git python3-pip python3-venv

# Clone repository and create virtual environment
cd /home/ubuntu
git clone [https://github.com/Umersh-DT/QuantBook-Bot.git](https://github.com/Umersh-DT/QuantBook-Bot.git)
cd QuantBook-Bot

python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
