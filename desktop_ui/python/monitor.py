import psutil
import platform
import warnings
import time

warnings.filterwarnings('ignore', category=FutureWarning)

class SystemMonitor:
    """Event"""

    LEVEL_NAMES = ['Event', 'Event', 'Event', 'Event']

    CPU_BASE = 35
    MEM_BASE = 45
    GPU_BASE = 20
    TEMP_BASE = 50

    def __init__(self):
        self.system = platform.system()
        self.last_net = psutil.net_io_counters()
        self.last_score = 100
        self.last_level = 'Event'
        self.last_level_change_time = time.time()

    def get_cpu_percent(self):
        """Event CPU Event"""
        return psutil.cpu_percent(interval=0.5)

    def get_memory_percent(self):
        """Event"""
        return psutil.virtual_memory().percent

    def get_disk_percent(self):
        """Event"""
        try:
            return psutil.disk_usage('/').percent
        except Exception:
            return psutil.disk_usage('C:\\').percent

    def get_network_speed(self):
        """Event（Event/Event）"""
        try:
            current_net = psutil.net_io_counters()
            upload = current_net.bytes_sent - self.last_net.bytes_sent
            download = current_net.bytes_recv - self.last_net.bytes_recv
            self.last_net = current_net
            return {
                "upload": upload,
                "download": download
            }
        except Exception:
            return {"upload": 0, "download": 0}

    def get_gpu_percent(self):
        """Event GPU Event"""
        try:
            if self.system == "Windows":
                import pynvml
                try:
                    pynvml.nvmlInit()
                    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                    gpu_percent = pynvml.nvmlDeviceGetUtilizationRates(handle).gpu
                    return gpu_percent
                except Exception:
                    return 0
                finally:
                    try:
                        pynvml.nvmlShutdown()
                    except Exception:
                        pass
            else:
                return 0
        except Exception:
            return 0

    def get_gpu_temperature(self):
        """Event GPU Event"""
        try:
            if self.system == "Windows":
                import pynvml
                try:
                    pynvml.nvmlInit()
                    handle = pynvml.nvmlDeviceGetHandleByIndex(0)
                    temp = pynvml.nvmlDeviceGetTemperature(handle, 0)
                    return temp
                except Exception:
                    return 0
                finally:
                    try:
                        pynvml.nvmlShutdown()
                    except Exception:
                        pass
            else:
                return 0
        except Exception:
            return 0

    def calculate_score(self, cpu, memory, gpu, gpu_temp):
        """
        Event（0-100）
        Event + Event：Event，Event
        """
        cpu_score = max(0, 100 - (cpu - self.CPU_BASE) * 2.0)
        mem_score = max(0, 100 - (memory - self.MEM_BASE) * 2.0)
        gpu_score = max(0, 100 - (gpu - self.GPU_BASE) * 2.0)
        temp_score = max(0, 100 - (gpu_temp - self.TEMP_BASE) * 2.5)

        critical_count = sum(1 for s in [cpu_score, mem_score, gpu_score, temp_score] if s < 40)

        if critical_count >= 3:
            penalty = 50
        elif critical_count == 2:
            penalty = 25
        elif critical_count == 1:
            penalty = 10
        else:
            penalty = 0

        base_score = (cpu_score * 0.35 + mem_score * 0.35 + 
                      gpu_score * 0.15 + temp_score * 0.15)

        score = base_score - penalty

        return max(0, min(100, score))

    def get_level(self, score):
        """
        Event（4 Event）
        0-25: Event
        26-50: Event
        51-75: Event
        76-100: Event
        """
        if score >= 76:
            return 'Event'
        elif score >= 51:
            return 'Event'
        elif score >= 26:
            return 'Event'
        else:
            return 'Event'

    def get_level_index(self, level):
        """Event（Event）"""
        try:
            return self.LEVEL_NAMES.index(level)
        except ValueError:
            return 4

    def get_all_data(self):
        """Event"""
        net = self.get_network_speed()
        cpu = self.get_cpu_percent()
        memory = self.get_memory_percent()
        gpu = self.get_gpu_percent()
        gpu_temp = self.get_gpu_temperature()

        score = self.calculate_score(cpu, memory, gpu, gpu_temp)
        level = self.get_level(score)

        level_changed = (level != self.last_level)
        if level_changed:
            self.last_level = level
            self.last_score = score
            self.last_level_change_time = time.time()
        else:
            self.last_score = score

        return {
            "cpu": cpu,
            "memory": memory,
            "disk": self.get_disk_percent(),
            "gpu": gpu,
            "gpu_temp": gpu_temp,
            "network": {
                "upload": net["upload"],
                "download": net["download"]
            },
            "performance_score": score,
            "performance_level": level,
            "level_changed": level_changed
        }

if __name__ == "__main__":
    monitor = SystemMonitor()
    data = monitor.get_all_data()
    print("Event:")
    print(f"CPU: {data['cpu']}%")
    print(f"Event：{data['memory']}%")
    print(f"Event：{data['disk']}%")
    print(f"GPU: {data['gpu']}%")
    print(f"GPU Event：{data['gpu_temp']}°C")
    print(f"Event：{data['network']['upload']} B/s")
    print(f"Event：{data['network']['download']} B/s")
