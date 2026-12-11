from simyaci.core.live_bridge import LiveBridge
import time

time.sleep(2)  # Give server time to start

lb = LiveBridge()
print("Mode:", lb.mode)
result = lb.chat("Merhaba")
print("Result:", result)
print("Mode is live:", result.get("mode") == "live")