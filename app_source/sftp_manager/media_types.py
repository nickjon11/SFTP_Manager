import posixpath
AUDIO = ('.mp3','.wav','.flac','.ogg','.m4a','.aac','.wma','.aiff','.aif','.opus')
VIDEO = ('.mp4','.mkv','.avi','.mov','.wmv','.webm','.mpeg','.mpg','.m4v','.vob')
MIME = dict(zip(AUDIO, ('audio/mpeg','audio/wav','audio/flac','audio/ogg','audio/mp4','audio/aac','audio/x-ms-wma','audio/aiff','audio/aiff','audio/ogg')))
MIME.update({'.mp4':'video/mp4','.mkv':'video/x-matroska'})
def extension(path): return posixpath.splitext(path)[1].lower()
