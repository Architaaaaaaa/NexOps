import random, time, urllib.request

while True:
    fid = random.choice([1, 2, 3])
    url = f"http://127.0.0.1:8000/api/simulate/{fid}" + ("?fault=1" if random.random() < 0.08 else "")
    print(fid, urllib.request.urlopen(urllib.request.Request(url, method="POST")).read().decode().strip())
    time.sleep(5)
