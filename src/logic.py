import os, re, sys, urllib
from datetime import datetime
import io
io.DEFAULT_BUFFER_SIZE = 8192 # Workaround for fingerprints to be consistent with pre-3.14 versions of python
import taglib, acoustid
from media_api import insertTrack, set_album_image, log
import image_api


## Make sure required environment varibles are set
if not os.environ.get("MEDIA_PREFIX"):
	sys.exit("\033[91mMEDIA_PREFIX not set\033[0m")
mediaprefix = os.environ.get("MEDIA_PREFIX")

verbose = False

def file_url(path):
	return mediaprefix + urllib.parse.quote(path, safe='/ ')

# The provenance of files in folders whose source is known, otherwise None
def folder_provenance(path):
	provenance_mapping = {
		'/ceol srl/bandcamp/': 'bandcamp',
		'/ceol srl/7digital/': '7digital',
		'/ceol srl/Amazon Music/': 'amazon',
		'/ceol srl/newgrounds/': 'newgrounds',
		'/ceol srl/iTunes/': 'itunes',
		'/ceol srl/qobuz/': 'qobuz',
	}
	for path_match, provenance_tag in provenance_mapping.items():
		if path_match in path:
			return provenance_tag
	return None

def scan_file(path):
	trackurl = file_url(path)
	try:
		filemetadata = taglib.File(path)
	except OSError:
		return None
	tags = {}
	for key, values in filemetadata.tags.items():
		if len(values) < 1:
			continue
		key = key.lower()
		value = " & ".join(values)
		if key not in ["title", "album", "artist", "year", "genre", "comment", "lyrics"]:
			continue
		if not value:
			continue
		tags[key] = [{"name": value}]

	# If there's no title in the ID3 tags, default to filename (ignoring extension)
	if "title" not in tags:
		tags["title"] = [{"name": path.split("/")[-1].rsplit(".", 1)[0]}]

	# Many tracks from compilation albums are tagged with an artist of "Various" - this is really unhelpful in a library context, so ignore this tag
	if "artist" in tags and tags["artist"] == [{"name": "Various"}]:
		del tags["artist"]

	# Check whether the file is in a folder of known provenance - if so, set the provenance tag
	provenance = folder_provenance(path)
	if provenance:
		tags["provenance"] = [{"name": provenance}]

	duration, fingerprint = acoustid.fingerprint_file(path, maxlength=60)

	if fingerprint.decode('UTF-8') in ["AQAAAA", "AQAAAQkz9UsCAQ"]:
		raise Exception("Empty Track")
	if duration < 1:
		raise Exception("Track with duration less than 1 second")
	trackdata = {
		"duration": int(duration),
		"tags": tags,
		"url": trackurl,
		"fingerprint": fingerprint.decode("UTF-8"),
	}
	return trackdata

def get_art_from_track(path):
	"""The file's front cover, or else its first picture.  Returns None if there isn't one that can be read, so the track still gets imported."""
	try:
		with taglib.File(path) as audio_file:
			pictures = audio_file.pictures
	except Exception as error:
		log("Can't read art from "+path+": "+str(error), error=True)
		return None
	if not pictures:
		return None
	return next((picture for picture in pictures if picture.picture_type == "Front Cover"), pictures[0]).data

def scan_insert_file(path):
	trackdata = scan_file(path)
	if trackdata is None:
		return
	art = get_art_from_track(path)
	if art:
		image_url = image_api.send_image(art, path, trackdata["url"], folder_provenance(path) or "ambiguous")
		if image_url:
			trackdata["tags"]["img"] = [{"name": image_url}]
	fingerprint = trackdata["fingerprint"] # insertTrack may remove it from trackdata
	insertTrack(trackdata)
	return fingerprint

def choose_cover(names):
	"""The name of the folder's cover image, or None if it isn't clear which one that is."""
	candidates = sorted((name for name in names if name.lower().endswith((".jpg", ".jpeg", ".png"))), key=str.lower)
	if len(candidates) == 1:
		return candidates[0]
	for name in candidates:
		words = set(re.findall("[a-z]+", os.path.splitext(name)[0].lower()))
		if words & {"cover", "folder", "front"} and not words & {"back", "cd", "inside", "inlay", "rear"}:
			return name
	return None

def send_cover(path, fingerprints):
	try:
		with open(path, "rb") as cover_file:
			cover = cover_file.read()
	except OSError as error:
		log("Can't read "+path+": "+str(error), error=True)
		return
	image_url = image_api.send_image(cover, path, file_url(path), folder_provenance(path) or "ambiguous")
	if image_url:
		set_album_image(image_url, fingerprints, os.path.dirname(path))

def log_scan_error(error, path):
	print("\033[91m ["+datetime.now().isoformat()+"] "+type(error).__name__ + " " + str(error) + " " + path + "\033[0m", file=sys.stderr)

def scan_folder(folder, names):
	"""Imports the folder's files and then sets its cover on their album.  Returns the number of errors."""
	errors = 0
	fingerprints = []
	for name in names:
		path = os.path.join(folder, name)
		try:
			fingerprint = scan_insert_file(path)
			if fingerprint:
				fingerprints.append(fingerprint)
		except Exception as error:
			log_scan_error(error, path)
			errors += 1
	cover = choose_cover(names)
	if cover and fingerprints:
		path = os.path.join(folder, cover)
		try:
			send_cover(path, fingerprints)
		except Exception as error:
			log_scan_error(error, path)
			errors += 1
	return errors
