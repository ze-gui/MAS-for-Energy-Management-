# dashboard.py
import requests
import matplotlib.pyplot as plt
from threading import Thread
import time
from flask import Flask, request, jsonify, send_file
from agents import DeviceAgent, SolarPanelAgent, BatteryAgent, PriceManagerAgent

app = Flask(__name__)
energy_data = []  # Armazena dados de energia para visualização

# Endpoint para obter dados de energia
@app.route('/energy_data', methods=['GET'])
def get_energy_data():
    indexed_energy_data = []
    for i, entry in enumerate(energy_data):
        day = i // 24 + 1
        hour = i % 24
        time_index = f"Day {day}, Hour {hour}:00"
        indexed_energy_data.append({
            "time": time_index,
            "total": entry["total"],
            "individual": entry["individual"]
        })

    return jsonify({"energy_data": indexed_energy_data})




# Endpoint para visualizar o consumo de energia ao longo do tempo
@app.route('/plot_energy_usage')
def plot_energy_usage():
    plt.figure()
    plt.plot(energy_data)
    plt.title("Energy Consumption Over Time")
    plt.xlabel("Time")
    plt.ylabel("Energy (kWh)")
    plt.savefig("/tmp/energy_usage_plot.png")
    plt.close()
    return send_file("/tmp/energy_usage_plot.png", mimetype='image/png')

# Endpoint para atualizar preferências do usuário
@app.route('/set_preference', methods=['POST'])
def set_preference():
    data = request.json
    preference_type = data.get('preference_type')
    value = data.get('value')
    print(f"Ajustando preferência do usuário: {preference_type} para {value}")
    return jsonify({"status": "success"})

@app.route('/set_light_power', methods=['POST'])
def set_light_power():
    data = request.json
    power_level = data.get('power_level', 'medium')
    USER_PREFERENCES['light_power'] = power_level
    print(f"Light power preference set to {power_level}")
    return jsonify({"status": "success", "light_power": power_level})

# Função para atualizar dados de energia periodicamente
def update_energy_data_periodically():
    while True:
        total_energy, agents_energy = get_energy_data_from_agents()
        energy_data.append({"total": total_energy, "individual": agents_energy})
        time.sleep(10)  # Update every simulated hourr


# Função para rodar o servidor Flask
def run_dashboard():
    thread = Thread(target=update_energy_data_periodically, daemon=True)
    thread.start()
    app.run(port=5000)

# Função simulada para obter dados dos agentes
def get_energy_data_from_agents():
    # Example: Replace this with actual logic to communicate with agents
    agents_energy_usage = {
        "heater": 1.2,
        "fridge": 0.8,
        "air_conditioner": 1.5,
        "lights": 2.3,
    }  # Simulated agent energy usage

    total_energy = sum(agents_energy_usage.values())  # Aggregate energy usage
    return total_energy, agents_energy_usage
