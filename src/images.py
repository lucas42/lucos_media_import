import hashlib, os, sys
from datetime import datetime
import requests, taglib

for variable in ["IMAGES_ORIGIN", "KEY_LUCOS_IMAGES", "SYSTEM", "ENVIRONMENT"]:
	if not os.environ.get(variable):
		sys.exit("\033[91m"+variable+" not set\033[0m")

FAILURE_LIMIT = 5
failures_in_a_row = 0

def log(message):
	print("\033[91m ["+datetime.now().isoformat()+"] "+message+"\033[0m", file=sys.stderr)

def given_up():
	return failures_in_a_row >= FAILURE_LIMIT

def send_art(path, source_uri, provenance):
	"""Sends the file's front cover, or else its first picture, to lucos_images.  Returns its URL, or None, so the track still gets imported."""
	global failures_in_a_row
	if given_up():
		return None
	try:
		with taglib.File(path) as audio_file:
			pictures = audio_file.pictures
	except Exception as error:
		log("Can't read art from "+path+": "+str(error))
		return None
	if not pictures:
		return None
	art = next((picture for picture in pictures if picture.picture_type == "Front Cover"), pictures[0]).data
	return send_image(art, path, source_uri, provenance)

def send_image(image, path, source_uri, provenance):
	"""Sends an image found at path to lucos_images.  Returns its URL, or None if it wasn't accepted."""
	global failures_in_a_row
	if given_up():
		return None
	try:
		response = requests.put(
			os.environ["IMAGES_ORIGIN"]+"/images/"+hashlib.sha256(image).hexdigest(),
			files={"file": image},
			data={"source_uri": source_uri, "provenance": provenance},
			auth=(os.environ["SYSTEM"]+"-"+os.environ["ENVIRONMENT"], os.environ["KEY_LUCOS_IMAGES"]),
			headers={"User-Agent": os.environ["SYSTEM"]}, allow_redirects=False, timeout=60,
		)
		if 400 <= response.status_code < 500 and response.status_code not in [401, 403]:
			log("lucos_images refused image from "+path+": "+str(response.status_code)+" "+response.text.strip())
			failures_in_a_row = 0
			return None
		response.raise_for_status()
		url = response.json()["url"]
	except (requests.RequestException, ValueError) as error:
		failures_in_a_row += 1
		log("Failed to send image from "+path+" to lucos_images: "+str(error))
		if given_up():
			log("Not sending any more images to lucos_images during this scan")
		return None
	failures_in_a_row = 0
	return url
