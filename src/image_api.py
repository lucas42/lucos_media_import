import hashlib, os, sys, requests
from media_api import log

if not os.environ.get("IMAGES_ORIGIN"):
	sys.exit("\033[91mIMAGES_ORIGIN not set\033[0m")
apiurl = os.environ.get("IMAGES_ORIGIN")
if (apiurl.endswith("/")):
	sys.exit("\033[91mDon't include a trailing slash in the images url\033[0m")

if not os.environ.get("KEY_LUCOS_IMAGES"):
	sys.exit("\033[91mKEY_LUCOS_IMAGES not set\033[0m")
apiKey = os.environ.get("KEY_LUCOS_IMAGES")

# lucos_images uses the client's system and environment as its username
for variable in ["SYSTEM", "ENVIRONMENT"]:
	if not os.environ.get(variable):
		sys.exit("\033[91m"+variable+" not set\033[0m")
apiUser = os.environ.get("SYSTEM")+"-"+os.environ.get("ENVIRONMENT")

session = requests.Session()
retries = requests.adapters.Retry(total=5, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
adapter = requests.adapters.HTTPAdapter(max_retries=retries)
session.mount(apiurl, adapter)

# Stop trying after this many failures in a row, so an outage doesn't stall a whole scan
FAILURE_LIMIT = 5
failures_in_a_row = 0

def given_up():
	return failures_in_a_row >= FAILURE_LIMIT

def send_image(image, path, source_uri, provenance):
	"""Sends an image found at path to lucos_images.  Returns its URL, or None if it wasn't accepted."""
	global failures_in_a_row
	if given_up():
		return None
	try:
		response = session.put(apiurl+"/images/"+hashlib.sha256(image).hexdigest(), files={"file": image}, data={"source_uri": source_uri, "provenance": provenance}, auth=(apiUser, apiKey), allow_redirects=False, timeout=60, headers={'User-Agent': os.environ.get("SYSTEM")})
		if 400 <= response.status_code < 500 and response.status_code not in [401, 403]:
			log("lucos_images refused image from "+path+": "+str(response.status_code)+" "+response.text.strip(), error=True)
			failures_in_a_row = 0
			return None
		response.raise_for_status()
		url = response.json()["url"]
	except (requests.RequestException, ValueError) as error:
		failures_in_a_row += 1
		log("Failed to send image from "+path+" to lucos_images: "+str(error), error=True)
		if given_up():
			log("Not sending any more images to lucos_images during this scan", error=True)
		return None
	failures_in_a_row = 0
	if (response.status_code == 201):
		log("imageAdded " + path)
	else:
		log("No change for image " + path, debug=True)
	return url
