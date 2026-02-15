import time

def simulate_time():
    day = 1
    hour = 0
    while True:
        # Print the current simulated day and hour
        print(f"Day {day}, Hour {hour}:00")

        # Increment the hour every 10 seconds
        time.sleep(10)
        hour += 1

        # Reset the hour and increment the day if 24 hours have passed
        if hour == 24:
            hour = 0
            day += 1
