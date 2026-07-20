MAX_WIDTH = 2560
MAX_HEIGHT = 1440
ROOT = "/NAS/TrueNAS_Applications/Transcode"

def print(text):
	with open(f"{ROOT}/log.txt", "a") as file:
		file.write(str(text) + "\n")

def clear():
	with open(f"{ROOT}/log.txt", "w") as file:
		file.write("")