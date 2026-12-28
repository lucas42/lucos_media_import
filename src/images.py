import hashlib, os, sys
from datetime import datetime
import requests, taglib

for variable in ["IMAGES_ORIGIN", "KEY_LUCOS_IMAGES", "SYSTEM", "ENVIRONMENT"]:
	if not os.environ.get(variable):
		sys.exit("\033[91m"+variable+" not set\033[0m")

MAX_BYTES = 10 * 1024 * 1024 # lucos_images refuses anything bigger
FAILURE_LIMIT = 5

def log(message):
	print("\033[91m ["+datetime.now().isoformat()+"] "+message+"\033[0m", file=sys.stderr)

def embedded_art(path):
	"""Returns the file's front cover, or else its first picture, or None."""
	with taglib.File(path) as audio_file:
		pictures = audio_file.pictures
	if not pictures:
		return None
	return next((picture for picture in pictures if picture.picture_type == "Front Cover"), pictures[0]).data

class ImageSender:
	def __init__(self):
		self.failures_in_a_row = 0

	@property
	def given_up(self):
		return self.failures_in_a_row >= FAILURE_LIMIT

	def send_art(self, path, source_uri, provenance):
		"""Sends the file's art to lucos_images and returns its URL, or None.  Never raises, so the track still gets imported."""
		if self.given_up:
			return None
		try:
			art = embedded_art(path)
		except Exception as error:
			log("Can't read art from "+path+": "+str(error))
			return None
		if not art:
			return None
		# Checked here, as lucos_images may close the connection before we can read its refusal
		if len(art) > MAX_BYTES:
			log("Art too big to send from "+path)
			return None
		try:
			response = requests.put(
				os.environ["IMAGES_ORIGIN"]+"/images/"+hashlib.sha256(art).hexdigest(),
				files={"file": art},
				data={"source_uri": source_uri, "provenance": provenance},
				auth=(os.environ["SYSTEM"]+"-"+os.environ["ENVIRONMENT"], os.environ["KEY_LUCOS_IMAGES"]),
				headers={"User-Agent": os.environ["SYSTEM"]}, allow_redirects=False, timeout=60,
			)
			if 400 <= response.status_code < 500 and response.status_code not in [401, 403]:
				log("lucos_images refused art from "+path+": "+str(response.status_code)+" "+response.text.strip())
				self.failures_in_a_row = 0
				return None
			if response.status_code not in [200, 201]:
				raise ValueError("Status "+str(response.status_code))
			url = response.json()["url"]
		except (requests.RequestException, ValueError, KeyError) as error:
			self.failures_in_a_row += 1
			log("Failed to send art from "+path+" to lucos_images: "+str(error))
			if self.given_up:
				log("Not sending any more art to lucos_images during this scan")
			return None
		self.failures_in_a_row = 0
		return url

sender = ImageSender()
