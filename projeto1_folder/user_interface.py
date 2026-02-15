import matplotlib.pyplot as plt

def plot_energy_usage(energy_data):
    plt.plot(energy_data)
    plt.title("Energy Consumption Over Time")
    plt.xlabel("Time")
    plt.ylabel("Energy (kWh)")
    plt.show()


def update_user_preferences(preference_type, value):
    # Função para atualizar as preferências do usuário (ex. temperatura, faixa de consumo)
    if preference_type == "temperature":
        print(f"User temperature preference set to {value}°C")
    elif preference_type == "energy_saving":
        print(f"Energy saving mode set to {value}")

def display_battery_status(battery_status):
    print(f"Current battery level: {battery_status}%")
    plt.bar(['Battery'], [battery_status])
    plt.ylim(0, 100)
    plt.ylabel('Battery Level (%)')
    plt.title('Battery Status')
    plt.show()

def update_light_power(preference_type, value):
    if preference_type == "light_power":
        print(f"Light power level set to {value}")

