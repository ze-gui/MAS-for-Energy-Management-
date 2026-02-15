from spade.agent import Agent
from spade.behaviour import PeriodicBehaviour, CyclicBehaviour
from spade.message import Message
from config import USER_PREFERENCES
import random
import asyncio
import re


# Track the current time for simulation purposes
simulated_day = 1
simulated_hour = 0
meal = 0
clothes = 0

is_heater_active = False  # Shared state to track the heater's status
is_air_conditioner_active = False  # Shared state for air conditioner

hourly_energy_consumption = []
hourly_grid_energy = []
daily_energy_consumption=0
daily_grid_consumption=0
daily_battery_consumption=0
price = 0
daily_price = 0
hourly_energy_consumption_per_device = {}
daily_energy_consumption_per_device = {}


async def simulate_time():
    global simulated_day, simulated_hour, meal, clothes, price, daily_price
    global hourly_energy_consumption, hourly_grid_energy, hourly_energy_consumption_per_device
    global daily_energy_consumption, daily_grid_consumption, daily_battery_consumption, daily_energy_consumption_per_device
    while True:
        # Aggregate and print energy usage for the last hour
        if simulated_hour > 0 or simulated_day != 1:  # Avoid printing for the first hour
            total_energy = sum(hourly_energy_consumption)
            daily_energy_consumption += total_energy
            grid_energy = sum(hourly_grid_energy)
            daily_grid_consumption += grid_energy
            cost = grid_energy * price
            daily_price += cost
            battery_energy = total_energy - grid_energy
            daily_battery_consumption += battery_energy
            for device, usage in hourly_energy_consumption_per_device.items():
                if device in daily_energy_consumption_per_device:
                    daily_energy_consumption_per_device[device] += usage
                else:
                    daily_energy_consumption_per_device[device] = usage

            if(simulated_hour != 0):
                print(f"\nTotal energy used in Hour {simulated_hour - 1}: {total_energy:.2f} kWh")
                print(f"Grid energy used in Hour {simulated_hour - 1}: {grid_energy:.2f} kWh and it cost {cost:.2f}€")
                print(f"Battery energy used in Hour {simulated_hour - 1}: {battery_energy:.2f} kWh")

                # Display individual device energy usage
                print("Individual device energy usage in the last hour:")
                for device, usage in hourly_energy_consumption_per_device.items():
                    print(f"  - {device}: {usage:.2f} kWh")
            else:
                print(f"\nTotal energy used in Hour {simulated_hour}: {total_energy:.2f} kWh")
                print(f"Grid energy used in Hour {simulated_hour}: {grid_energy:.2f} kWh and it cost {cost:.2f}€")
                print(f"Battery energy used in Hour {simulated_hour}: {battery_energy:.2f} kWh")

                # Display individual device energy usage
                print("Individual device energy usage in the last hour:")
                for device, usage in hourly_energy_consumption_per_device.items():
                    print(f"  - {device}: {usage:.2f} kWh")

            # Reset for the next hour
            hourly_energy_consumption = []
            hourly_grid_energy = []
            hourly_energy_consumption_per_device.clear()

        # Print the current simulated day and hour
        print(f"\n\n\nSimulated Time -> Day {simulated_day}, Hour {simulated_hour}:00")

        await asyncio.sleep(10)  # Non-blocking sleep for time simulation
        simulated_hour += 1

        # Reset the hour and increment the day if 24 hours have passed
        if simulated_hour == 24:
            print(f"\nTotal energy used in Day {simulated_day}: {daily_energy_consumption:.2f} kWh")
            print(f"Grid energy used in Day {simulated_day}: {daily_grid_consumption:.2f} kWh and it cost {daily_price:.2f}€")
            print(f"Battery energy used in Day {simulated_day}: {daily_battery_consumption:.2f} kWh")
            print("Individual device energy usage in the last day:")
            for device, usage in daily_energy_consumption_per_device.items():
                print(f"  - {device}: {usage:.2f} kWh")
            simulated_hour = 0
            simulated_day += 1
            daily_energy_consumption = 0
            daily_grid_consumption= 0
            daily_battery_consumption = 0
            daily_energy_consumption_per_device.clear()

        if simulated_hour == 12 or simulated_hour == 19:
            meal += 1

        if simulated_hour == 22:
            clothes += 5

        if (simulated_day % 4) == 0:
            clothes += 2


def get_current_hour():
    """Returns the current simulated hour."""
    global simulated_hour
    return simulated_hour


class DeviceAgent(Agent):
    def __init__(self, jid, password, device_type):
        super().__init__(jid, password)
        self.device_type = device_type
        self.energy_usage = 0  # Consumo inicial de energia em kWh
        self.temperature = 20  # Temperatura atual (para dispositivos como aquecedores)
        self.lighting_level = 100 if device_type == "light" else None  # Nível de iluminação
        self.critical = device_type in ["heater", "air_conditioner"]  # Dispositivos críticos que mantêm conforto

    class DeviceBehaviour(PeriodicBehaviour):
        last_active_hour = -1  # Initialize to a value not in the simulated hour range
        async def run(self):
            global meal, clothes, simulated_hour, price
            global hourly_energy_consumption, hourly_grid_energy
            current_hour = get_current_hour()

            if self.last_active_hour == current_hour:
                return  # Skip if the hour hasn't changed

            self.last_active_hour = current_hour  # Update to the current hour
            print(f"[{self.agent.device_type}] Activating for Hour {current_hour}.")

            msg = Message(to="price_manager@localhost")
            msg.set_metadata("performative", "request_price")
            msg.body = "REQUEST_PRICE"
            await self.send(msg)

            response = await self.receive(timeout=10)
            if response:
                price = float(response.body)
                print(f"[{self.agent.device_type}] Current price received: {price:.2f}")

                battery_msg = Message(to="battery@localhost")
                battery_msg.set_metadata("performative", "request")
                battery_msg.body = "REQUEST_BATTERY_USAGE"
                await self.send(battery_msg)

                battery_response = await self.receive(timeout=10)
                if battery_response:
                    match = re.search(r"Current storage: ([\d.]+) kWh", battery_response.body)
                    available_energy = float(match.group(1))

                    if self.agent.critical:
                        message_to_send = await self.agent.manage_comfort(price, available_energy)
                        if message_to_send:
                            await self.send(message_to_send)  # Send the message to BatteryAgent

                            # Wait for the battery's response
                            battery_response = await self.receive(timeout=10)
                            if battery_response and battery_response.body == "BATTERY_INSUFFICIENT":
                                print(
                                    f"[{self.agent.device_type}] Battery insufficient. Using grid for {self.agent.energy_usage:.2f} kWh.")
                                hourly_grid_energy.append(self.agent.energy_usage)  # Append to grid usage
                            elif battery_response and battery_response.body == "BATTERY_USED":
                                print(
                                    f"[{self.agent.device_type}] Successfully used battery for {self.agent.energy_usage:.2f} kWh.")
                            else:
                                print(f"[{self.agent.device_type}] No response from BatteryAgent. Defaulting to grid.")
                                hourly_grid_energy.append(self.agent.energy_usage)
                        else:
                            print(f"[{self.agent.device_type}] Defaulting to grid.")
                            hourly_grid_energy.append(self.agent.energy_usage)


                    elif self.agent.device_type =="dishwasher":
                        # Operate only if battery is full or price is low
                        if (available_energy >= 25 or price <= 0.15) and meal >= 2 and USER_PREFERENCES["energy_saving_mode"] != "low":
                            meal = 0
                            print(f"[{self.agent.device_type}] Activating as conditions are met.")
                            message_to_send = await self.agent.adjust_usage_based_on_price(price, available_energy)
                            if message_to_send:
                                await self.send(message_to_send)  # Send the message to BatteryAgent

                                # Wait for the battery's response
                                battery_response = await self.receive(timeout=10)
                                if battery_response and battery_response.body == "BATTERY_INSUFFICIENT":
                                    print(
                                        f"[{self.agent.device_type}] Battery insufficient. Using grid for {self.agent.energy_usage:.2f} kWh.")
                                    hourly_grid_energy.append(self.agent.energy_usage)  # Append to grid usage
                                elif battery_response and battery_response.body == "BATTERY_USED":
                                    print(
                                        f"[{self.agent.device_type}] Successfully used battery for {self.agent.energy_usage:.2f} kWh.")
                                else:
                                    print(
                                        f"[{self.agent.device_type}] No response from BatteryAgent. Defaulting to grid.")
                                    hourly_grid_energy.append(self.agent.energy_usage)
                            else:
                                print(f"[{self.agent.device_type}] Defaulting to grid.")
                                hourly_grid_energy.append(self.agent.energy_usage)

                        elif (available_energy >= 25 or price <= 0.15) and meal >= 1 and USER_PREFERENCES["energy_saving_mode"] == "low":
                            meal = 0
                            print(f"[{self.agent.device_type}] Activating as conditions are met.")
                            message_to_send = await self.agent.adjust_usage_based_on_price(price, available_energy)
                            if message_to_send:
                                await self.send(message_to_send)  # Send the message to BatteryAgent

                                # Wait for the battery's response
                                battery_response = await self.receive(timeout=10)
                                if battery_response and battery_response.body == "BATTERY_INSUFFICIENT":
                                    print(
                                        f"[{self.agent.device_type}] Battery insufficient. Using grid for {self.agent.energy_usage:.2f} kWh.")
                                    hourly_grid_energy.append(self.agent.energy_usage)  # Append to grid usage
                                elif battery_response and battery_response.body == "BATTERY_USED":
                                    print(
                                        f"[{self.agent.device_type}] Successfully used battery for {self.agent.energy_usage:.2f} kWh.")
                                else:
                                    print(
                                        f"[{self.agent.device_type}] No response from BatteryAgent. Defaulting to grid.")
                                    hourly_grid_energy.append(self.agent.energy_usage)
                            else:
                                print(f"[{self.agent.device_type}] Defaulting to grid.")
                                hourly_grid_energy.append(self.agent.energy_usage)

                        else:
                            print(f"[{self.agent.device_type}] Conditions not met. Not activating.")
                            self.energy_usage = 0  # No operation
                            if(available_energy < 25 and price <= 0.15):
                                print(f"Not enough energy in battery.")
                            if (price >= 0.15 and available_energy >= 25):
                                print(f"The price is too high.")
                            if(available_energy < 25 and price >= 0.15):
                                print(f"Not enough energy in battery and  the price is too high.")
                            if (meal < 2):
                                print(f"Not enough meal: {meal}.")

                    elif self.agent.device_type =="washing_machine":
                        # Operate only if battery is full or price is low
                        if (available_energy >= 25 or price <= 0.15) and clothes >= 15 and USER_PREFERENCES["energy_saving_mode" != "low"]:
                            clothes -= 15
                            print(f"[{self.agent.device_type}] Activating as conditions are met.")
                            message_to_send = await self.agent.adjust_usage_based_on_price(price, available_energy)
                            if message_to_send:
                                await self.send(message_to_send)  # Send the message to BatteryAgent

                                # Wait for the battery's response
                                battery_response = await self.receive(timeout=10)
                                if battery_response and battery_response.body == "BATTERY_INSUFFICIENT":
                                    print(
                                        f"[{self.agent.device_type}] Battery insufficient. Using grid for {self.agent.energy_usage:.2f} kWh.")
                                    hourly_grid_energy.append(self.agent.energy_usage)  # Append to grid usage
                                elif battery_response and battery_response.body == "BATTERY_USED":
                                    print(
                                        f"[{self.agent.device_type}] Successfully used battery for {self.agent.energy_usage:.2f} kWh.")
                                else:
                                    print(
                                        f"[{self.agent.device_type}] No response from BatteryAgent. Defaulting to grid.")
                                    hourly_grid_energy.append(self.agent.energy_usage)
                            else:
                                print(f"[{self.agent.device_type}] Defaulting to grid.")
                                hourly_grid_energy.append(self.agent.energy_usage)

                        elif (available_energy >= 25 or price <= 0.15) and clothes >= 5 and USER_PREFERENCES["energy_saving_mode" == "low"]:
                            clothes = 0
                            print(f"[{self.agent.device_type}] Activating as conditions are met.")
                            message_to_send = await self.agent.adjust_usage_based_on_price(price, available_energy)
                            if message_to_send:
                                await self.send(message_to_send)  # Send the message to BatteryAgent

                                # Wait for the battery's response
                                battery_response = await self.receive(timeout=10)
                                if battery_response and battery_response.body == "BATTERY_INSUFFICIENT":
                                    print(
                                        f"[{self.agent.device_type}] Battery insufficient. Using grid for {self.agent.energy_usage:.2f} kWh.")
                                    hourly_grid_energy.append(self.agent.energy_usage)  # Append to grid usage
                                elif battery_response and battery_response.body == "BATTERY_USED":
                                    print(
                                        f"[{self.agent.device_type}] Successfully used battery for {self.agent.energy_usage:.2f} kWh.")
                                else:
                                    print(
                                        f"[{self.agent.device_type}] No response from BatteryAgent. Defaulting to grid.")
                                    hourly_grid_energy.append(self.agent.energy_usage)
                            else:
                                print(f"[{self.agent.device_type}] Defaulting to grid.")
                                hourly_grid_energy.append(self.agent.energy_usage)

                        else:
                            print(f"[{self.agent.device_type}] Conditions not met. Not activating.")
                            self.energy_usage = 0  # No operation
                            if (available_energy < 25 and price <= 0.15):
                                print(f"Not enough energy in battery.")
                            if (price >= 0.15 and available_energy >= 25):
                                print(f"The price is too high.")
                            if (available_energy < 25 and price >= 0.15):
                                print(f"Not enough energy in battery and  the price is too high.")
                            if (clothes < 15):
                                print(f"Not enough clothes: {clothes}.")

                    elif self.agent.device_type == "light" and not (6 <= current_hour < 8 or 18 <= current_hour <= 22):
                        print(f"[{self.agent.device_type}] Not active, there is light outside or is sleeping time.")
                        self.agent.energy_usage = 0  # Lights off

                    else:
                        message_to_send = await self.agent.adjust_usage_based_on_price(price, available_energy)
                        if message_to_send:
                            await self.send(message_to_send)  # Send the message to BatteryAgent

                            # Wait for the battery's response
                            battery_response = await self.receive(timeout=10)
                            if battery_response and battery_response.body == "BATTERY_INSUFFICIENT":
                                print(
                                    f"[{self.agent.device_type}] Battery insufficient. Using grid for {self.agent.energy_usage:.2f} kWh.")
                                hourly_grid_energy.append(self.agent.energy_usage)  # Append to grid usage
                            elif battery_response and battery_response.body == "BATTERY_USED":
                                print(
                                    f"[{self.agent.device_type}] Successfully used battery for {self.agent.energy_usage:.2f} kWh.")
                            else:
                                print(
                                    f"[{self.agent.device_type}] No response from BatteryAgent. Defaulting to grid.")
                                hourly_grid_energy.append(self.agent.energy_usage)
                        else:
                            print(f"[{self.agent.device_type}] Defaulting to grid.")
                            hourly_grid_energy.append(self.agent.energy_usage)

            hourly_energy_consumption.append(self.agent.energy_usage)
            hourly_energy_consumption_per_device[self.agent.device_type] = self.agent.energy_usage

    async def manage_comfort(self, price, available_energy):
        """Manage energy consumption for critical devices while maintaining comfort."""
        preferred_temperature = USER_PREFERENCES["temperature"]
        global is_heater_active, is_air_conditioner_active

        if self.device_type == "heater":
            if is_air_conditioner_active:
                print(f"[{self.device_type}] Skipping operation as air conditioner is active.")
                self.energy_usage = 0
                return None  # No message to send

            if self.temperature < preferred_temperature:
                self.energy_usage = 2.5 if USER_PREFERENCES["price_sensitivity"] == "low" else 1
                self.temperature += 2 if USER_PREFERENCES["price_sensitivity"] == "low" else 1
                print(f"[{self.device_type}] Temperature next hour: {self.temperature}°C. Maintaining at preference of {preferred_temperature}°C with energy usage: {self.energy_usage} kWh.")

            else:
                self.energy_usage = 0.5 if self.temperature == preferred_temperature else 0
                print(f"[{self.device_type}] Temperature next hour: {self.temperature}°C. Maintaining at preference of {preferred_temperature}°C with energy usage: {self.energy_usage} kWh.")

            is_heater_active = self.energy_usage > 0

            if await self.check_battery_usage(available_energy, self.energy_usage):
                battery_msg = Message(to="battery@localhost")
                battery_msg.set_metadata("performative", "consume_energy")
                battery_msg.body = str(self.energy_usage)
                return battery_msg

            return None  # Return None if no message is to be sent

        elif self.device_type == "air_conditioner":
            if is_heater_active:
                print(f"[{self.device_type}] Skipping operation as heater is active.")
                self.energy_usage = 0
                return None  # No message to send
            # Controla para manter a temperatura desejada, priorizando a bateria
            if self.temperature > preferred_temperature:
                self.energy_usage = 2.5 if USER_PREFERENCES["price_sensitivity"] == "low" else 1
                self.temperature -= 2 if USER_PREFERENCES["price_sensitivity"] == "low" else 1
                print(f"[{self.device_type}] Temperature next hour: {self.temperature}°C. Maintaining at preference of {preferred_temperature}°C with energy usage: {self.energy_usage} kWh.")

            else:
                self.energy_usage = 0.5 if self.temperature == preferred_temperature else 0
                print(f"[{self.device_type}] Temperature next hour: {self.temperature}°C. Maintaining at preference of {preferred_temperature}°C with energy usage: {self.energy_usage} kWh.")

                # Print current temperature
            is_air_conditioner_active = self.energy_usage > 0

            if await self.check_battery_usage(available_energy, self.energy_usage):
                battery_msg = Message(to="battery@localhost")
                battery_msg.set_metadata("performative", "consume_energy")
                battery_msg.body = str(self.energy_usage)
                return battery_msg

            return None  # Return None if no message is to be sent

            # Add new device types handling in DeviceAgent's setup and behavior
        elif self.device_type == "dishwasher":
            # Add behavior for dishwasher
            self.energy_usage = 1.2  # Example energy usage
            return self.energy_usage


        elif self.device_type == "washing_machine":
            # Add behavior for washing machine
            self.energy_usage = 1  # Example energy usage
            return self.energy_usage


        elif self.device_type == "fridge":
            self.energy_usage = 0.15  # Fridge energy usage from the provided config
            return self.energy_usage



        elif self.device_type == "light":
            light_power = USER_PREFERENCES["light_power"]
            if light_power == "low":
                self.energy_usage = 0.05
            elif light_power == "medium":
                self.energy_usage = 0.075
            elif light_power == "high":
                self.energy_usage = 0.1
            return self.energy_usage

    async def adjust_usage_based_on_price(self, price, available_energy):
        print(f"[{self.device_type}] Entering adjust_usage_based_on_price function.")  # Debug start point

        # Use the comfort-adjusted energy usage instead of a hardcoded value
        comfort_adjusted_usage = await self.manage_comfort(price, available_energy)

        sensitivity = USER_PREFERENCES["price_sensitivity"]
        if self.device_type != "light":
            if sensitivity == "low":
                usage_multiplier = 1.0  # No adjustment; full usage
                print(f"[{self.device_type}] Low sensitivity: full usage applied.")
            elif sensitivity == "medium":
                usage_multiplier = 0.6 if price < 0.5 else 0.3  # Adjust based on price
                print(f"[{self.device_type}] Medium sensitivity: usage multiplier set to {usage_multiplier}.")
            elif sensitivity == "high":
                usage_multiplier = 0.4 if price < 0.5 else 0.0  # Drastically reduce or pause usage at high prices
                print(f"[{self.device_type}] High sensitivity: usage multiplier set to {usage_multiplier}.")

            # Apply the calculated multiplier to the comfort-adjusted energy usage
            original_usage = comfort_adjusted_usage  # Store the comfort-adjusted usage for reference
            self.energy_usage = comfort_adjusted_usage * usage_multiplier
            # Final print statement to confirm energy usage
            print(f"[{self.device_type}] Adjusted energy usage from {original_usage:.3f} kWh to {self.energy_usage:.3f} kWh (multiplier: {usage_multiplier}) based on price and sensitivity ({sensitivity}).")
        else:
            print(f"[{self.device_type}] Adjusted energy usage {self.energy_usage:.3f} from preference.")
        
        if await self.check_battery_usage(available_energy, self.energy_usage):
            battery_msg = Message(to="battery@localhost")
            battery_msg.set_metadata("performative", "consume_energy")
            battery_msg.body = str(self.energy_usage)
            return battery_msg
        return None

    async def check_battery_usage(self, available_energy, energy):
        """Verifica se a energia da bateria recebida é suficiente para a carga do dispositivo."""
        if available_energy >= energy:
            print(f"[{self.device_type}] Battery has sufficient energy ({available_energy} kWh).")
            return True  # Usa a bateria
        print(f"[{self.device_type}] Insufficient battery energy {available_energy}. Checking grid")
        return False  # Bateria insuficiente, considerar a rede

    def calculate_proposal(self, price):
        """Calcula uma proposta de consumo considerando o conforto."""
        preferred_temperature = USER_PREFERENCES["temperature"]

        # Dispositivos críticos ajustam as suas propostas com base no conforto e no preço
        if self.critical:
            if self.device_type == "heater" and self.temperature < preferred_temperature:
                return self.energy_usage if price < 0.5 else self.energy_usage * 0.75
            elif self.device_type == "air_conditioner" and self.temperature > preferred_temperature:
                return self.energy_usage if price < 0.5 else self.energy_usage * 0.75
            else:
                return max(1, self.energy_usage * 0.5)

        # Dispositivos não críticos ajustam o consumo baseado no preço
        return self.energy_usage * (0.5 if price > 0.5 else 1)

    async def setup(self):
        print(f"{self.device_type} Agent started.")
        self.add_behaviour(self.DeviceBehaviour(period=10)) # Executa a cada 10 segundos


class SolarPanelAgent(Agent):
    def __init__(self, jid, password):
        super().__init__(jid, password)
        self.generation_capacity = 5  # Capacidade máxima de geração (kWh)

    class SolarGenerationBehaviour(PeriodicBehaviour):
        async def run(self):
            current_hour = get_current_hour()  # Use the new method to get the current hour
            print(f"[Solar Panel] Current hour: {current_hour}, running generation logic.")

            if 6 <= current_hour < 9:
                generated_energy = self.agent.generation_capacity * 0.4  # Morning (low sunlight)
            elif 9 <= current_hour < 12:
                generated_energy = self.agent.generation_capacity * 0.7  # Late morning (rising sunlight)
            elif 12 <= current_hour < 15:
                generated_energy = self.agent.generation_capacity * 1.0  # Midday (peak sunlight)
            elif 15 <= current_hour < 18:
                generated_energy = self.agent.generation_capacity * 0.7  # Afternoon (declining sunlight)
            elif 18 <= current_hour <= 19:
                generated_energy = self.agent.generation_capacity * 0.3  # Evening (low sunlight)
            else:
                generated_energy = 0  # Nighttime (no sunlight)

            print(f"[Solar Panel] Generated {generated_energy:.3f} kWh.")
            if generated_energy > 0:
                msg = Message(to="battery@localhost")
                msg.set_metadata("performative", "inform")
                msg.body = str(generated_energy)
                await self.send(msg)
                print(f"[Solar Panel] Sent {generated_energy:.3f} kWh to battery.")
            else:
                print("[Solar Panel] No energy generated (nighttime).")

    async def setup(self):
        print("Solar Panel Agent started.")
        self.add_behaviour(self.SolarGenerationBehaviour(period=10))  # Period is in seconds


class BatteryAgent(Agent):
    def __init__(self, jid, password):
        super().__init__(jid, password)
        self.capacity = 20  # Maximum capacity in kWh
        self.storage = 0  # Current stored energy in kWh

    class BatteryStorageBehaviour(CyclicBehaviour):

        async def run(self):
            msg = await self.receive(timeout=10)
            if msg:
                print(f"[Battery] Received message: {msg.body}")

                if msg.metadata.get("performative") == "inform":
                    # Add received energy to storage
                    incoming_energy = float(msg.body)
                    if self.agent.storage < self.agent.capacity:
                        self.agent.storage = min(self.agent.storage + incoming_energy, self.agent.capacity)
                        print(f"[Battery] Stored {incoming_energy:.3f} kWh. New storage: {self.agent.storage:.3f} kWh.")
                    else:
                        print("[Battery] Storage full. Cannot accept more energy.")

                if msg.metadata.get("performative") == "consume_energy":
                    # Inline method to get the price
                    async def get_current_price():
                        price_request_msg = Message(to="price_manager@localhost")
                        price_request_msg.set_metadata("performative", "request_price")
                        price_request_msg.body = "REQUEST_PRICE"
                        await self.send(price_request_msg)

                        response = await self.receive(timeout=10)

                        if response and response.metadata.get("performative") == "inform":
                            return float(response.body)

                        print("[Battery] Failed to retrieve current price. Assuming 0.")
                        return 0.0  # Default price if no response is received

                    # Retrieve the current price
                    current_price = await get_current_price()
                    requested_energy = float(msg.body)

                    # Evaluate battery usage conditions
                    if self.agent.storage >= requested_energy and (current_price > 0.4 or self.agent.storage > 15):
                        self.agent.storage -= requested_energy
                        print(f"[Battery] Consumed {requested_energy:.3f} kWh. Remaining storage: {self.agent.storage:.3f} kWh.")
                        response = Message(to=str(msg.sender))
                        response.set_metadata("performative", "inform")
                        response.body = "BATTERY_USED"
                        await self.send(response)

                    else:
                        print(f"[Battery] Conditions not met to consume {requested_energy:.3f} kWh. "
                              f"Storage: {self.agent.storage:.3f}, Price: {current_price:.2f}€.")
                        response = Message(to=str(msg.sender))
                        response.set_metadata("performative", "inform")
                        response.body = "BATTERY_INSUFFICIENT"
                        await self.send(response)

                elif msg.metadata.get("performative") == "request" and msg.body == "REQUEST_BATTERY_USAGE":
                    # Respond with the current storage
                    response = Message(to=str(msg.sender))
                    response.set_metadata("performative", "inform")
                    response.body = f"Current storage: {self.agent.storage} kWh."
                    await self.send(response)

    async def setup(self):
        print("Battery Agent started.")
        self.add_behaviour(self.BatteryStorageBehaviour())




class PriceManagerAgent(Agent):
    def __init__(self, jid, password):
        super().__init__(jid, password)
        self.current_price = random.uniform(0.08, 0.15) # Preço inicial padrão

    def calculate_dynamic_price(self):
        """Sets realistic prices based on the hour of the day."""
        current_hour = get_current_hour()  # Use the new method to get the current hour

        if 6 <= current_hour < 12:
            self.current_price = random.uniform(0.15, 0.25)  # Morning rates
        elif 12 <= current_hour < 18:
            self.current_price = random.uniform(0.25, 0.40)  # Afternoon rates
        elif 18 <= current_hour <= 22:
            self.current_price = random.uniform(0.30, 0.75)  # Peak evening rates
        else:
            self.current_price = random.uniform(0.08, 0.15)  # Nighttime rates

    class DynamicPriceBehaviour(CyclicBehaviour):
        async def run(self):
            # Store the current interval to detect changes
            current_interval = self.get_time_interval()

            while True:
                new_interval = self.get_time_interval()
                if new_interval != current_interval:
                    # Update the price only when the interval changes
                    current_interval = new_interval
                    self.agent.calculate_dynamic_price()
                    print(f"[Price Manager] Updated energy price: {self.agent.current_price:.2f}€ per kWh.")

                await asyncio.sleep(10)  # Check for interval changes every 10 seconds

        def get_time_interval(self):
            """Returns the current time interval based on the hour of the day."""
            current_hour = get_current_hour()

            if 6 <= current_hour < 12:
                return "morning"
            elif 12 <= current_hour < 18:
                return "afternoon"
            elif 18 <= current_hour <= 22:
                return "evening_peak"
            else:
                return "night"

    class ContractNetInitiatorBehaviour(CyclicBehaviour):
        async def run(self):
            """Inicia o processo de contrato para otimizar o consumo."""
            # Enviar solicitação para todos os agentes de dispositivos
            msg = Message()
            msg.set_metadata("performative", "call_for_proposal")
            msg.body = str(self.agent.current_price)
            msg.to = "heater@localhost, fridge@localhost, battery@localhost"
            await self.send(msg)
            print("[Price Manager]€ Sent call for proposals to devices.")

            # Receber propostas dos agentes
            proposals = []
            for _ in range(3):  # Esperando propostas de cada agente
                response = await self.receive(timeout=10)
                if response and response.metadata.get("performative") == "proposal":  # Filtra apenas propostas
                    try:
                        consumption = float(response.body)  # Converte apenas se for um número
                        proposals.append((response.sender, consumption))
                    except ValueError:
                        print(f"Received non-numeric proposal: {response.body}")

            # Selecionar a melhor proposta (menor consumo)
            if proposals:
                best_proposal = min(proposals, key=lambda x: x[1])
                accept_msg = Message(to=str(best_proposal[0]))
                accept_msg.set_metadata("performative", "accept_proposal")
                await self.send(accept_msg)
                print(
                    f"[Price Manager] Accepted proposal from {best_proposal[0]} with consumption {best_proposal[1]} kWh.")

    class HandlePriceRequestBehaviour(CyclicBehaviour):
        async def run(self):
            msg = await self.receive(timeout=10)
            if msg and msg.metadata.get("performative") == "request_price" and msg.body == "REQUEST_PRICE":
                # Respond with the current price
                response = Message(to=str(msg.sender))
                response.set_metadata("performative", "inform")
                response.body = str(self.agent.current_price)
                await self.send(response)
                print(f"[Price Manager] Sent current price {self.agent.current_price:.2f} to {msg.sender}")


    async def setup(self):
        # Adiciona comportamento para negociar consumo
        self.add_behaviour(self.ContractNetInitiatorBehaviour())
        # Adiciona comportamento para responder a solicitações de preço
        self.add_behaviour(self.HandlePriceRequestBehaviour())
        # Adiciona comportamento para atualizar o preço dinamicamente
        self.add_behaviour(self.DynamicPriceBehaviour())

