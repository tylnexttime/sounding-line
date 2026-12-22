#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fast_encoder.py -- text to a 384-number vector, with the model all-MiniLM-L6-v2 through onnxruntime.

Needs numpy, onnxruntime and tokenizers, not torch: sentence-transformers gives the same vectors but takes 10 to 20 s to
import, and every recall is a new process. Nothing is downloaded here; get_model.py does that, once, when you run it.

The model is looked for in <memory home>/models/all-MiniLM-L6-v2, then in the Hugging Face cache.
CLAUDETYL_ENCODER=st uses sentence-transformers instead, if you have installed it.
"""
import glob
import os

import paths

MODEL_NAME = 'all-MiniLM-L6-v2'
DIM = 384
MAX_TOKENS = 256                                          # what sentence-transformers uses for this model


def find_model():
    """(model.onnx, tokenizer.json) or (None, None)."""
    places = [paths.MODEL_DIR]
    for cache in (os.environ.get('HF_HOME'), os.path.join(os.path.expanduser('~'), '.cache', 'huggingface')):
        if cache:
            places += sorted(glob.glob(os.path.join(
                cache, 'hub', 'models--sentence-transformers--' + MODEL_NAME, 'snapshots', '*')))
    for place in places:
        tokenizer = os.path.join(place, 'tokenizer.json')
        for model in (os.path.join(place, 'model.onnx'), os.path.join(place, 'onnx', 'model.onnx')):
            if os.path.isfile(model) and os.path.isfile(tokenizer):
                return model, tokenizer
    return None, None


def load(threads=4):
    """(encode, 'ok') or (None, why not). encode(text) or encode([texts]) gives unit vectors as float32."""
    model, tokenizer = find_model()
    if not model:
        return None, 'the model is not here yet; fetch it once with: ct get_model.py'
    try:
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads            # never take every core of the machine
        options.inter_op_num_threads = 1
        session = ort.InferenceSession(model, options, providers=['CPUExecutionProvider'])
        tok = Tokenizer.from_file(tokenizer)
        tok.enable_truncation(MAX_TOKENS)
        tok.enable_padding()
    except Exception as exc:                               # noqa: BLE001  a missing package or a damaged file
        return None, '%s: %s' % (type(exc).__name__, exc)
    names = {i.name for i in session.get_inputs()}

    def encode(text):
        batch = tok.encode_batch([text] if isinstance(text, str) else list(text))
        ids = np.array([b.ids for b in batch], dtype=np.int64)
        mask = np.array([b.attention_mask for b in batch], dtype=np.int64)
        feed = {'input_ids': ids, 'attention_mask': mask, 'token_type_ids': np.zeros_like(ids)}
        hidden = session.run(None, {k: v for k, v in feed.items() if k in names})[0]
        m = mask[..., None].astype(np.float32)
        v = (hidden * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
        v = (v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-12, None)).astype(np.float32)
        return v[0] if isinstance(text, str) else v
    return encode, 'ok'


def _sentence_transformers():
    os.environ.setdefault('HF_HUB_OFFLINE', '1')          # never fetch anything behind the reader's back
    os.environ.setdefault('TRANSFORMERS_OFFLINE', '1')
    os.environ.setdefault('HF_HUB_DISABLE_PROGRESS_BARS', '1')
    try:
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer('sentence-transformers/' + MODEL_NAME, device='cpu')
    except Exception as exc:                               # noqa: BLE001
        return None, 'sentence-transformers: %s: %s' % (type(exc).__name__, str(exc).split('\n')[0])
    return (lambda text: model.encode(text, normalize_embeddings=True, show_progress_bar=False).astype('float32')), \
        'ok (sentence-transformers)'


_CACHED = None


def get_encoder():
    """(encode, note), loaded once per process. encode is None when texts cannot be compared by meaning here."""
    global _CACHED
    if _CACHED is None:
        _CACHED = _sentence_transformers() if os.environ.get('CLAUDETYL_ENCODER', '').strip().lower() == 'st' else load()
    return _CACHED
