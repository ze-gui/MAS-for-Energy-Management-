from spade import run
import asyncio
from agents import DeviceAgent, SolarPanelAgent, BatteryAgent, PriceManagerAgent, simulate_time
from threading import Thread
import time
import dashboard  # Importa o novo script para o dashboard


async def main():
    # Inicia agentes de dispositivos
    heater = DeviceAgent("heater@localhost", "password", device_type="heater")
    air_conditioner = DeviceAgent("air_conditioner@localhost", "password", device_type="air_conditioner")
    fridge = DeviceAgent("fridge@localhost", "password", device_type="fridge")
    dishwasher = DeviceAgent("dishwasher@localhost", "password", device_type="dishwasher")
    washing_machine = DeviceAgent("washing_machine@localhost", "password", device_type="washing_machine")
    lights = DeviceAgent("lights@localhost", "password", device_type="light")

    # Inicia agentes de energia renovável
    solar_panel = SolarPanelAgent("solar_panel@localhost", "password")
    battery = BatteryAgent("battery@localhost", "password")

    # Inicia agente de gerenciamento de preços
    price_manager = PriceManagerAgent("price_manager@localhost", "password")

    # Start all agents
    await price_manager.start()
    await solar_panel.start()
    await battery.start()
    await heater.start()
    await air_conditioner.start()
    await fridge.start()
    await dishwasher.start()
    await washing_machine.start()
    await lights.start()

    # Iniciar o Dashboard em uma thread separada
    dashboard_thread = Thread(target=dashboard.run_dashboard, daemon=True)
    dashboard_thread.start()

    # Manter o sistema ativo
    try:
        while True:
            await asyncio.sleep(0)
    except KeyboardInterrupt:
        print("Shutting down agents...")

        # Finalizar todos os agentes
        await price_manager.stop()
        await solar_panel.stop()
        await battery.stop()
        await heater.stop()
        await fridge.stop()
        await air_conditioner.stop()
        await dishwasher.stop()
        await washing_machine.stop()
        await lights.stop()


if __name__ == "__main__":
    # Start the time simulation in a separate thread
    time_thread = Thread(target=lambda: asyncio.run(simulate_time()), daemon=True)
    time_thread.start()

    # Run the main event loop
    asyncio.run(main())


