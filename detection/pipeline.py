import torch

from ml.model import EMOTIONS, WEIGHTS, Encoder, Head, decode_audio


class EmotionModel:
    def __init__(self):
        saved = torch.load(WEIGHTS, weights_only=True)
        self.version = saved["version"]
        self.encoder = Encoder()
        self.head = Head(**saved["settings"])
        self.head.load_state_dict(saved["weights"])
        self.head.eval()

    @torch.inference_mode()
    def predict(self, recording):
        """Bytes of a recording -> {emotion: probability}. Raises UnreadableAudio."""
        features = self.encoder(decode_audio(recording))
        probabilities = self.head(features[None]).softmax(dim=1)[0].tolist()
        return dict(zip(EMOTIONS, probabilities))
