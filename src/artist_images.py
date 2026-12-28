#! /usr/local/bin/python3
# One-off: moves the artist photos and default images from staticmedia to lucos_images (#242). Safe to re-run.
import hashlib, os, re, sys
import requests
from media_api import session, apiurl, apiKey

STATIC_ORIGIN = "https://staticmedia.l42.eu"
OTHER_IMAGES = {
	"artists/404.jpg": "bbc-music",
	"music-pic.png": "self-made",
	"music-error.png": "self-made",
}
TIMEOUT = 60

for variable in ["IMAGES_ORIGIN", "KEY_LUCOS_IMAGES", "SYSTEM", "ENVIRONMENT"]:
	if not os.environ.get(variable):
		sys.exit("\033[91m"+variable+" not set\033[0m")
images_origin = os.environ.get("IMAGES_ORIGIN")
images_auth = (os.environ.get("SYSTEM")+"-"+os.environ.get("ENVIRONMENT"), os.environ.get("KEY_LUCOS_IMAGES"))
user_agent = {"User-Agent": os.environ.get("SYSTEM")}
api_headers = {"Authorization": "Bearer "+apiKey, **user_agent}

def list_artist_photos():
	response = requests.get(STATIC_ORIGIN+"/artists/", headers=user_agent, timeout=TIMEOUT)
	response.raise_for_status()
	return sorted(re.findall(r'href="([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\.jpg"', response.text))

def send_image(path, provenance):
	source_uri = STATIC_ORIGIN+"/"+path
	original = requests.get(source_uri, headers=user_agent, timeout=TIMEOUT)
	original.raise_for_status()
	response = requests.put(
		images_origin+"/images/"+hashlib.sha256(original.content).hexdigest(),
		files={"file": original.content},
		data={"source_uri": source_uri, "provenance": provenance},
		auth=images_auth, headers=user_agent, allow_redirects=False, timeout=TIMEOUT,
	)
	response.raise_for_status()
	return response.json()["url"]

def api_get(path, params=None):
	response = session.get(apiurl+path, params=params, headers=api_headers, allow_redirects=False, timeout=TIMEOUT)
	response.raise_for_status()
	return response.json()

def find_tracks(mbid):
	return api_get("/v3/tracks", {"p.mbid_artist": mbid, "page": "all"})["tracks"]

def link_photo(mbid, image_url):
	"""Sets the photo on its artist. Returns None if the artist now has it, otherwise why not."""
	tracks = find_tracks(mbid)
	if not tracks:
		return "no tracks have this MBID"
	artists = {}
	without_artist = 0
	for track in tracks:
		tags = track["tags"].get("artist", [])
		if not tags:
			without_artist += 1
		for tag in tags:
			artists[tag.get("uri", "")] = tag["name"]
	names = ", ".join(sorted(artists.values()))
	if without_artist:
		return "{} of {} tracks have no artist (others: {})".format(without_artist, len(tracks), names or "none")
	if len(artists) != 1:
		return "tracks point to several artists: "+names
	artist_id = re.search(r"/artists/(\d+)$", next(iter(artists))).group(1)
	artist = api_get("/v3/artists/"+artist_id)
	if artist.get("image"):
		if artist["image"] == image_url:
			return None
		return artist["name"]+" already has a different image"
	response = session.put(apiurl+"/v3/artists/"+artist_id, json={"name": artist["name"], "image": image_url}, headers=api_headers, allow_redirects=False, timeout=TIMEOUT)
	response.raise_for_status()
	return None

def main():
	photos = list_artist_photos()
	if not photos:
		sys.exit("\033[91mNo artist photos found on "+STATIC_ORIGIN+"\033[0m")
	find_tracks(photos[0]) # Fail before sending anything if the media API won't let us read
	print("Found {} artist photos".format(len(photos)))

	sent = set()
	linked = 0
	leftovers = []
	for mbid in photos:
		image_url = send_image("artists/"+mbid+".jpg", "bbc-music")
		sent.add(image_url)
		reason = link_photo(mbid, image_url)
		if reason:
			leftovers.append((mbid, reason))
		else:
			linked += 1
	for path, provenance in OTHER_IMAGES.items():
		image_url = send_image(path, provenance)
		sent.add(image_url)
		print(path+": "+image_url)

	print("Sent {} files, making {} images".format(len(photos)+len(OTHER_IMAGES), len(sent)))
	print("Photos on their artist: {}".format(linked))
	print("Photos left over: {}".format(len(leftovers)))
	for mbid, reason in leftovers:
		print("  "+mbid+": "+reason)

if __name__ == "__main__":
	main()
