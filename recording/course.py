"""The whole course: lesson 4 as approved, the merged TypeScript lessons 5-7 and lessons 8-21."""

import content_more_b  # noqa: F401  (adds lessons 15-21)
import content_sample  # noqa: F401  (adds lesson 22)
from content import LESSONS as BASE
from content_merged import LESSONS as MERGED
from content_more_a import LESSONS as MORE

LESSONS = {4: BASE[4], **MERGED, **MORE}
