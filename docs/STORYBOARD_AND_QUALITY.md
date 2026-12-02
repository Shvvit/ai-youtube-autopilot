# Storyboard and quality gates

The storyboard agent converts a validated Short script into 3–8 ordered scenes. Every scene
must quote a contiguous narration excerpt verbatim and reference a claim already present in
the script's verified citation list. Only the final scene may omit claim references, and then
only when it exactly matches the script's non-factual closing call-to-action.

The FFprobe quality checker inspects the rendered MP4 on the remote worker. It requires both
audio and video streams, 1080×1920 dimensions, a duration within the configured range, and
confirmed license/attribution metadata for every declared visual asset.

These checks do not judge whether visuals are aesthetically good, whether the narration is
factually true beyond the upstream evidence gate, or whether audio is pleasant. They also do
not discover or download images. The worker must have FFprobe installed.
