"""A small temporal CNN over the 10 s feature sequence before each label.

Input: ``X`` of shape (n, T, F), the 10 s features (raw and z-scored) at each
10 s step of the 3 minutes before a label, oldest first
(backend/app/training_data.py). The model:

    causal 1-D convolution (kernel K, C channels) -> ReLU
    -> mean over time, and the last step -> linear -> effort

Seeing the whole sequence, it can weigh *how* load built up, which the window
features summarise only as totals. It's written in numpy (forward pass,
backprop and Adam) so it runs anywhere the rest of ml/ runs; PyTorch would be
the choice for anything bigger. ``tests/test_temporal.py`` checks the
gradients numerically.

It isn't deployed: live estimates use the tabular model. It's a research
comparison in the evaluation report.
"""

from __future__ import annotations

import numpy as np


class TemporalCNN:
    def __init__(self, channels: int = 16, kernel: int = 3, epochs: int = 300, lr: float = 0.01,
                 weight_decay: float = 1e-3, seed: int = 42):
        self.channels, self.kernel, self.epochs = channels, kernel, epochs
        self.lr, self.weight_decay, self.seed = lr, weight_decay, seed

    # -- parameters ---------------------------------------------------------
    def _init(self, n_features: int) -> None:
        rng = np.random.default_rng(self.seed)
        fan_in = self.kernel * n_features
        self.params = {
            "W1": rng.normal(0, np.sqrt(2 / fan_in), (fan_in, self.channels)),
            "b1": np.zeros(self.channels),
            "w2": rng.normal(0, np.sqrt(1 / (2 * self.channels)), 2 * self.channels),
            "b2": np.zeros(1),
        }

    def _patches(self, X: np.ndarray) -> np.ndarray:
        """(n, T, F) -> (n, T', K*F): each step with the K-1 before it (causal, no padding)."""
        T = X.shape[1]
        return np.concatenate([X[:, k:T - self.kernel + 1 + k] for k in range(self.kernel)], axis=2)

    def _forward(self, Xp: np.ndarray, params: dict) -> tuple[np.ndarray, dict]:
        H = Xp @ params["W1"] + params["b1"]
        A = np.maximum(H, 0)
        P = np.concatenate([A.mean(axis=1), A[:, -1]], axis=1)  # (n, 2C)
        y = P @ params["w2"] + params["b2"][0]
        return y, {"H": H, "A": A, "P": P}

    def _loss_grads(self, Xp: np.ndarray, t: np.ndarray, params: dict) -> tuple[float, dict]:
        n, Tp, _ = Xp.shape
        C = self.channels
        y, c = self._forward(Xp, params)
        r = y - t
        loss = float(np.mean(r ** 2)) + self.weight_decay * float((params["W1"] ** 2).sum() + (params["w2"] ** 2).sum())
        dy = 2 * r / n
        g = {"w2": c["P"].T @ dy + 2 * self.weight_decay * params["w2"], "b2": np.array([dy.sum()])}
        dP = np.outer(dy, params["w2"])
        dA = np.repeat(dP[:, None, :C] / Tp, Tp, axis=1)
        dA[:, -1] += dP[:, C:]
        dH = dA * (c["H"] > 0)
        g["W1"] = Xp.reshape(-1, Xp.shape[2]).T @ dH.reshape(-1, C) + 2 * self.weight_decay * params["W1"]
        g["b1"] = dH.sum(axis=(0, 1))
        return loss, g

    # -- sklearn-like API ----------------------------------------------------
    def fit(self, X: np.ndarray, y: np.ndarray) -> TemporalCNN:
        X = np.asarray(X, float)
        flat = X.reshape(-1, X.shape[2])
        self.mean_, self.std_ = flat.mean(0), flat.std(0) + 1e-6
        self.y_mean_ = float(np.mean(y))
        Xp = self._patches((X - self.mean_) / self.std_)
        t = np.asarray(y, float) - self.y_mean_
        self._init(X.shape[2])
        m = {k: np.zeros_like(v) for k, v in self.params.items()}
        v = {k: np.zeros_like(p) for k, p in self.params.items()}
        b1, b2, eps = 0.9, 0.999, 1e-8
        for step in range(1, self.epochs + 1):
            _, g = self._loss_grads(Xp, t, self.params)
            for k in self.params:
                m[k] = b1 * m[k] + (1 - b1) * g[k]
                v[k] = b2 * v[k] + (1 - b2) * g[k] ** 2
                mh, vh = m[k] / (1 - b1 ** step), v[k] / (1 - b2 ** step)
                self.params[k] = self.params[k] - self.lr * mh / (np.sqrt(vh) + eps)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        Xp = self._patches((np.asarray(X, float) - self.mean_) / self.std_)
        return self._forward(Xp, self.params)[0] + self.y_mean_
