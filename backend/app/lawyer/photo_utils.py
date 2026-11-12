GENERATED_PHOTO_FILENAME_PREFIX = "generated-"
GENERATED_PHOTO_ATTRIBUTION = "Generated Photos"


def get_photo_attribution(filename: str | None) -> str | None:
    if filename and filename.startswith(GENERATED_PHOTO_FILENAME_PREFIX):
        return GENERATED_PHOTO_ATTRIBUTION
    return None
