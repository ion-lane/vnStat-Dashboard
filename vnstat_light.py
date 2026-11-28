#!/usr/bin/env python3

import argparse
import json
import subprocess
import sys
import calendar

from pathlib import Path
from datetime import datetime


def get_data(binary):
    try:
        result = subprocess.run(
            [binary, "--json"],
            capture_output=True,
            text=True,
            check=True
        )
        return json.loads(result.stdout)

    except FileNotFoundError:
        sys.exit("ERROR: vnstat not found")

    except subprocess.CalledProcessError as e:
        sys.exit("ERROR: " + e.stderr)

    except json.JSONDecodeError:
        sys.exit("ERROR: Invalid vnstat JSON")


def date_label(date, mode):
    if mode == "hour":
        return "{:02d}.{:02d} {:02d}:00".format(
            date.get("day", 0),
            date.get("month", 0),
            date.get("hour", 0)
        )

    if mode == "day":
        return "{:02d}.{:02d}".format(
            date.get("day", 0),
            date.get("month", 0)
        )

    if mode == "month":
        return "{:02d}.{}".format(
            date.get("month", 0),
            date.get("year", 0)
        )

    return str(date.get("year", ""))


def updated_label(updated):
    if not updated:
        return "Unknown"

    try:
        d = updated.get("date", {})
        t = updated.get("time", {})

        return "{:04d}-{:02d}-{:02d} {:02d}:{:02d}".format(
            d.get("year", 0),
            d.get("month", 0),
            d.get("day", 0),
            t.get("hour", 0),
            t.get("minutes", 0)
        )

    except (AttributeError, TypeError):
        return "Unknown"


def period_seconds(date, mode, now):
    year = date.get("year", now.year)
    month = date.get("month", 1)
    day = date.get("day", 1)
    hour = date.get("hour", 0)

    try:
        if mode == "hour":
            start = datetime(year, month, day, hour)

            if (
                start.year == now.year
                and start.month == now.month
                and start.day == now.day
                and start.hour == now.hour
            ):
                return max(
                    1,
                    int((now - start).total_seconds())
                )

            return 3600

        if mode == "day":
            start = datetime(year, month, day)

            if start.date() == now.date():
                return max(
                    1,
                    int((now - start).total_seconds())
                )

            return 86400

        if mode == "month":
            start = datetime(year, month, 1)

            if start.year == now.year and start.month == now.month:
                return max(
                    1,
                    int((now - start).total_seconds())
                )

            days = calendar.monthrange(year, month)[1]
            return days * 86400

        if mode == "year":
            start = datetime(year, 1, 1)

            if year == now.year:
                return max(
                    1,
                    int((now - start).total_seconds())
                )

            days = 366 if calendar.isleap(year) else 365
            return days * 86400

    except (ValueError, TypeError):
        pass

    return 1


def prepare_interface(interface, now):
    traffic = interface.get("traffic", {})

    def prepare_rows(key, mode, limit):
        rows = traffic.get(key, [])

        rows = sorted(
            rows,
            key=lambda r: (
                r.get("date", {}).get("year", 0),
                r.get("date", {}).get("month", 0),
                r.get("date", {}).get("day", 0),
                r.get("date", {}).get("hour", 0)
            )
        )

        result = []

        for row in rows[-limit:]:
            date = row.get("date", {})

            rx = row.get("rx", 0)
            tx = row.get("tx", 0)

            seconds = period_seconds(date, mode, now)

            result.append({
                "label": date_label(date, mode),
                "rx": rx,
                "tx": tx,
                "rx_speed": rx * 8 / seconds,
                "tx_speed": tx * 8 / seconds
            })

        return result

    total = traffic.get("total", {})

    return {
        "name": interface.get("name", "Unknown"),
        "alias": interface.get("alias", ""),
        "updated": updated_label(interface.get("updated")),
        "total_rx": total.get("rx", 0),
        "total_tx": total.get("tx", 0),
        "hour": prepare_rows("hour", "hour", 24),
        "day": prepare_rows("day", "day", 30),
        "month": prepare_rows("month", "month", 12),
        "year": prepare_rows("year", "year", 10)
    }


HTML = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">

<title>vnStat Dashboard</title>

<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>

<style>

:root {
    color-scheme: white;
    --bg: #f4f6f9;
    --card: white;
    --border: #e5e5e5;
    --text: #263445;
    --muted: #8995a8;
    --rx: #22c55e;
    --tx: #3b82f6;
}

* {
    box-sizing: border-box;
}

body {
    margin: 0;
    padding: 25px;
    background: var(--bg);
    color: var(--text);
    font-family: Arial, sans-serif;
}

.container {
    max-width: 1400px;
    margin: auto;
}

header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 15px;
    margin-bottom: 25px;
}

h1 {
    font-size: 26px;
    margin: 0;
}

select {
    background: var(--card);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 15px;
    font-size: 15px;
}

.stats {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 15px;
    margin-bottom: 20px;
}

.card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px;
    min-width: 0;
    box-shadow: 0 2px 5px #ddd;
}

.stat-title {
    color: var(--muted);
    font-size: 13px;
    margin-bottom: 12px;
}

.stat-value {
    font-size: 25px;
    font-weight: bold;
}

.rx {
    color: var(--rx);
}

.tx {
    color: var(--tx);
}

.charts {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 15px;
}

.chart-card {
    height: 340px;
}

.chart-card h3 {
    margin: 0 0 15px;
    font-size: 16px;
}

.chart-container {
    position: relative;
    height: 270px;
}

.speed-card {
    margin-bottom: 30px;
    height: 390px;
}

.speed-card h3 {
    margin: 0 0 15px;
    font-size: 16px;
}

.speed-container {
    position: relative;
    height: 315px;
}

.footer {
    margin-top: 20px;
    text-align: center;
    color: var(--muted);
    font-size: 12px;
}

@media(max-width: 800px) {

    .stats {
        grid-template-columns: 1fr;
    }

    .charts {
        grid-template-columns: 1fr;
    }

    body {
        padding: 15px;
    }

}

</style>
</head>

<body>

<div class="container">

<header>
    <h1>vnStat Dashboard</h1>
    <select id="interface"></select>
</header>


<!-- TOTAL STATISTICS -->

<div class="stats">

    <div class="card">
        <div class="stat-title">Total Download</div>
        <div class="stat-value rx" id="total-rx">-</div>
    </div>

    <div class="card">
        <div class="stat-title">Total Upload</div>
        <div class="stat-value tx" id="total-tx">-</div>
    </div>

    <div class="card">
        <div class="stat-title">Last Database Update</div>
        <div class="stat-value" style="font-size:17px"
             id="updated">-</div>
    </div>

</div>


<!-- 24 HOURS SPEED CHART -->

<div class="card speed-card">

    <h3>Network Speed (Last 24 Hours)</h3>

    <div class="speed-container">
        <canvas id="hourSpeed"></canvas>
    </div>

</div>


<!-- TRAFFIC STATISTICS -->

<h2>Traffic Statistics</h2>

<div class="charts">

    <div class="card chart-card">
        <h3>Hourly Traffic (24 hours)</h3>

        <div class="chart-container">
            <canvas id="hourChart"></canvas>
        </div>
    </div>

    <div class="card chart-card">
        <h3>Daily Traffic (30 days)</h3>

        <div class="chart-container">
            <canvas id="dayChart"></canvas>
        </div>
    </div>

    <div class="card chart-card">
        <h3>Monthly Traffic (12 months)</h3>

        <div class="chart-container">
            <canvas id="monthChart"></canvas>
        </div>
    </div>

    <div class="card chart-card">
        <h3>Yearly Traffic</h3>

        <div class="chart-container">
            <canvas id="yearChart"></canvas>
        </div>
    </div>

</div>


<div class="footer">
    Generated by vnstat.py |
    <span id="generated"></span>
</div>

</div>


<script>

const DATA = __DATA__;

const charts = {};


function bytes(value) {

    const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];

    let i = 0;

    while (value >= 1024 && i < units.length - 1) {
        value /= 1024;
        i++;
    }

    return value.toFixed(2) + ' ' + units[i];
}


function speed(value) {

    const units = ['bps', 'Kbps', 'Mbps', 'Gbps', 'Tbps'];

    let i = 0;

    while (value >= 1000 && i < units.length - 1) {
        value /= 1000;
        i++;
    }

    return value.toFixed(2) + ' ' + units[i];
}


// ORIGINAL TRAFFIC CHARTS
// Appearance and behavior preserved.

function makeChart(id, rows) {

    if (charts[id]) {
        charts[id].destroy();
    }

    const labels = rows.map(x => x.label);

    charts[id] = new Chart(
        document.getElementById(id),
        {
            type: 'bar',

            data: {
                labels: labels,

                datasets: [
                    {
                        label: 'Download',
                        data: rows.map(x => x.rx / 1048576),
                        backgroundColor: '#22c55e',
                        borderRadius: 4
                    },
                    {
                        label: 'Upload',
                        data: rows.map(x => x.tx / 1048576),
                        backgroundColor: '#3b82f6',
                        borderRadius: 4
                    }
                ]
            },

            options: {
                responsive: true,
                maintainAspectRatio: false,

                interaction: {
                    intersect: false,
                    mode: 'index'
                },

                plugins: {
                    legend: {
                        labels: {
                            color: '#263445'
                        }
                    },

                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.dataset.label +
                                    ': ' +
                                    bytes(context.raw * 1048576);
                            }
                        }
                    }
                },

                scales: {
                    x: {
                        ticks: {
                            color: '#777',
                            maxRotation: 45
                        },

                        grid: {
                            color: '#e5e5e5'
                        }
                    },

                    y: {
                        beginAtZero: true,

                        title: {
                            display: true,
                            text: 'Traffic (MiB)',
                            color: '#777'
                        },

                        ticks: {
                            color: '#777'
                        },

                        grid: {
                            color: '#e5e5e5'
                        }
                    }
                }
            }
        }
    );
}


// ZABBIX-STYLE SPEED CHART

function makeSpeedChart(id, rows) {

    if (charts[id]) {
        charts[id].destroy();
    }

    charts[id] = new Chart(
        document.getElementById(id),
        {
            type: 'line',

            data: {
                labels: rows.map(x => x.label),

                datasets: [
                    {
                        label: 'RX - Download',

                        data: rows.map(x => x.rx_speed),

                        borderColor: '#22c55e',

                        backgroundColor: 'rgba(34,197,94,0.08)',

                        borderWidth: 2,

                        pointRadius: 0,

                        pointHoverRadius: 5,

                        tension: 0.2,

                        fill: true
                    },

                    {
                        label: 'TX - Upload',

                        data: rows.map(x => x.tx_speed),

                        borderColor: '#3b82f6',

                        backgroundColor: 'rgba(59,130,246,0.08)',

                        borderWidth: 2,

                        pointRadius: 0,

                        pointHoverRadius: 5,

                        tension: 0.2,

                        fill: true
                    }
                ]
            },

            options: {
                responsive: true,

                maintainAspectRatio: false,

                interaction: {
                    intersect: false,
                    mode: 'index'
                },

                plugins: {
                    legend: {
                        labels: {
                            color: '#263445',
                            usePointStyle: true
                        }
                    },

                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.dataset.label +
                                    ': ' + speed(context.raw);
                            }
                        }
                    }
                },

                scales: {
                    x: {
                        ticks: {
                            color: '#777',
                            maxRotation: 45
                        },

                        grid: {
                            color: '#e5e5e5'
                        }
                    },

                    y: {
                        beginAtZero: true,

                        title: {
                            display: true,
                            text: 'Network speed',
                            color: '#777'
                        },

                        ticks: {
                            color: '#777',

                            callback: function(value) {
                                return speed(value);
                            }
                        },

                        grid: {
                            color: '#e5e5e5'
                        }
                    }
                }
            }
        }
    );
}


// RENDER DASHBOARD

function render(index) {

    const item = DATA.interfaces[index];

    document.getElementById('total-rx').textContent =
        bytes(item.total_rx);

    document.getElementById('total-tx').textContent =
        bytes(item.total_tx);

    document.getElementById('updated').textContent =
        item.updated;


    // Speed chart: last 24 hours.

    makeSpeedChart('hourSpeed', item.hour);


    // Original traffic charts.

    makeChart('hourChart', item.hour);

    makeChart('dayChart', item.day);

    makeChart('monthChart', item.month);

    makeChart('yearChart', item.year);
}


// INTERFACE SELECTOR

const selector = document.getElementById('interface');

DATA.interfaces.forEach((item, index) => {

    const option = document.createElement('option');

    option.value = index;

    option.textContent = item.name +
        (item.alias ? ' (' + item.alias + ')' : '');

    selector.appendChild(option);

});


selector.addEventListener('change', function() {

    render(Number(this.value));

});


if (DATA.interfaces.length > 0) {

    render(0);

} else {

    document.querySelector('.charts').textContent =
        'No vnStat interfaces found';

}


document.getElementById('generated').textContent =
    DATA.generated;

</script>

</body>
</html>
'''


def generate(data, output):

    now = datetime.now()

    interfaces = []

    for interface in data.get("interfaces", []):
        interfaces.append(
            prepare_interface(interface, now)
        )

    payload = {
        "generated": now.strftime("%Y-%m-%d %H:%M:%S"),
        "interfaces": interfaces
    }

    json_data = json.dumps(
        payload,
        ensure_ascii=False
    ).replace("<", "\\u003c")

    page = HTML.replace("__DATA__", json_data)

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    output.write_text(
        page,
        encoding="utf-8"
    )

    print("Dashboard generated:", output)
    print("Interfaces:", len(interfaces))


def main():

    parser = argparse.ArgumentParser(
        description="Generate static vnStat HTML dashboard"
    )

    parser.add_argument(
        "-o",
        "--output",
        default="/var/www/html/vnstat/index.html"
    )

    parser.add_argument(
        "-b",
        "--binary",
        default="vnstat"
    )

    args = parser.parse_args()

    data = get_data(args.binary)

    generate(
        data,
        Path(args.output)
    )


if __name__ == "__main__":
    main()

