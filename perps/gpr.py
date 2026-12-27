"""Gaussian process regression on past prices, as in Jin and Xu (2025). Design: docs/perps/rules/study-gpr-paper.md."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import numpy as np
from scipy.linalg import cho_solve, cholesky, solve_triangular
from scipy.linalg.lapack import dpotri
from scipy.optimize import minimize

KERNELS = ("exponential", "squared exponential", "matern 3/2", "matern 5/2", "rational quadratic")
BASES = ("none", "constant", "linear", "quadratic")
CONFIGS = [dict(zip(("kernel", "own_scales", "basis", "standardize"), c, strict=True))
           for c in product(KERNELS, (False, True), BASES, (False, True))]
# With a length scale for each input, standardizing changes nothing: the scales absorb it.
DISTINCT = [c for c in CONFIGS if c["standardize"] or not c["own_scales"]]
BLOCKS = 11  # ten folds, each trained on every block before the one it is judged on
FIRST_STEPS = 12  # from every starting point; only the best one goes on
STEPS = 100  # most optimizer steps for the best one
NOISE_FLOOR = 0.01  # share of the spread of prices, MATLAB's own floor
TALLEST = 100  # times the spread of prices; higher only adds rounding error
SCALES = (1e-2, 1e4)  # length scales allowed, times the spread of the input


def lagged(price: np.ndarray, lags: int) -> tuple[np.ndarray, np.ndarray]:
    """Rows of the last ``lags`` prices, latest first, and the price that followed."""
    x = np.column_stack([price[lags - 1 - k:len(price) - 1 - k] for k in range(lags)])
    return x, price[lags:]


def basis(x: np.ndarray, kind: str) -> np.ndarray:
    one = np.ones((len(x), 1))
    return np.hstack({"none": [one[:, :0]], "constant": [one], "linear": [one, x], "quadratic": [one, x, x**2]}[kind])


def shape(kind: str, r2: np.ndarray, power: float) -> tuple[np.ndarray, np.ndarray]:
    """Kernel with unit height, and minus twice its slope in the squared distance."""
    if kind == "squared exponential":
        k = np.exp(-0.5 * r2)
        return k, k
    if kind == "rational quadratic":
        base = 1 + r2 / (2 * power)
        k = base**-power
        return k, k / base
    r = np.sqrt(r2)
    if kind == "exponential":
        k = np.exp(-r)
        return k, np.divide(k, r, out=np.zeros_like(k), where=r > 1e-5)  # a point on itself has no slope
    if kind == "matern 3/2":
        e = np.exp(-np.sqrt(3) * r)
        return (1 + np.sqrt(3) * r) * e, 3 * e
    e = np.exp(-np.sqrt(5) * r)
    return (1 + np.sqrt(5) * r + 5 / 3 * r2) * e, 5 / 3 * (1 + np.sqrt(5) * r) * e


def squared_distance(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    out = np.maximum((a**2).sum(1)[:, None] + (b**2).sum(1)[None] - 2 * a @ b.T, 0.0)
    if a is b:
        np.fill_diagonal(out, 0.0)  # exact, where the sum above leaves a rounding error
    return out


@dataclass
class Model:
    config: dict
    theta: np.ndarray  # logs: length scale(s), height, noise, and the power of the rational quadratic
    x: np.ndarray
    alpha: np.ndarray
    beta: np.ndarray
    center: np.ndarray
    spread: np.ndarray
    likelihood: float = np.nan  # log

    def predict(self, x: np.ndarray) -> np.ndarray:
        z = (x - self.center) / self.spread
        n = z.shape[1] if self.config["own_scales"] else 1
        scale, height = np.exp(self.theta[:n]), np.exp(2 * self.theta[n])
        power = np.exp(self.theta[n + 2]) if self.config["kernel"] == "rational quadratic" else 1.0
        k = height * shape(self.config["kernel"], squared_distance(z / scale, self.x / scale), power)[0]
        return basis(z, self.config["basis"]) @ self.beta + k @ self.alpha


def fit(x: np.ndarray, y: np.ndarray, config: dict, start: np.ndarray | None = None) -> Model:
    """Maximum likelihood, with the basis weights solved exactly at every step."""
    center = x.mean(0) if config["standardize"] else np.zeros(x.shape[1])
    spread = x.std(0) if config["standardize"] else np.ones(x.shape[1])
    z = (x - center) / spread
    h, kind, n = basis(z, config["basis"]), config["kernel"], z.shape[1] if config["own_scales"] else 1
    rational = kind == "rational quadratic"
    apart = squared_distance(z, z) if n == 1 else None

    def solve(theta):
        scale, height, noise = np.exp(theta[:n]), np.exp(2 * theta[n]), np.exp(2 * theta[n + 1])
        power = np.exp(theta[n + 2]) if rational else 1.0
        scaled = z / scale
        r2 = apart / scale[0]**2 if n == 1 else squared_distance(scaled, scaled)
        unit, slope = shape(kind, r2, power)
        full = height * unit
        full[np.diag_indices_from(full)] += noise
        low = cholesky(full, lower=True, overwrite_a=True, check_finite=False)
        beta = np.zeros(0)
        if h.shape[1]:
            a = solve_triangular(low, h, lower=True, check_finite=False)
            b = solve_triangular(low, y, lower=True, check_finite=False)
            beta = np.linalg.lstsq(a, b, rcond=None)[0]
        rest = y - h @ beta
        return low, beta, rest, cho_solve((low, True), rest, check_finite=False), scaled, r2, unit, slope, height, noise, power

    def loss(theta):
        try:
            low, _, rest, alpha, scaled, r2, unit, slope, height, noise, power = solve(theta)
        except np.linalg.LinAlgError:
            return 1e10, np.zeros_like(theta)
        value = 0.5 * rest @ alpha + np.log(np.diag(low)).sum()
        half = np.tril(dpotri(low, lower=1)[0])  # the inverse; LAPACK fills only the lower half
        w = half + half.T
        w[np.diag_indices_from(w)] /= 2
        w -= np.outer(alpha, alpha)
        grad = np.empty_like(theta)
        weight = np.multiply(w, slope, out=slope if slope is not unit else None)
        weight *= height
        if n == 1:
            grad[0] = 0.5 * np.vdot(weight, r2)
        else:  # sum of weight * (difference in one column) squared, without building it
            total = weight.sum(1)
            grad[:n] = total @ scaled**2 - np.einsum("ij,ij->j", scaled, weight @ scaled)
        grad[n] = np.vdot(w, unit) * height
        grad[n + 1] = np.trace(w) * noise
        if rational:
            base = 1 + r2 / (2 * power)
            grad[n + 2] = 0.5 * height * (w * unit * power * (r2 / (2 * power * base) - np.log(base))).sum()
        return value, grad

    width = np.log(z.std(0)) if n > 1 else np.log([z.std(0).mean()])
    size, tail = np.log(y.std()), [0.0] if rational else []
    # MATLAB's start (half signal, half noise), one near "same as yesterday", and the last fold's answer if given.
    starts = [np.r_[width, size - np.log(2) / 2, size - np.log(2) / 2, tail],
              np.r_[width + np.log(10), size + np.log(3), size + np.log(0.1), tail]] + ([] if start is None else [start])
    limits = [(w + np.log(SCALES[0]), w + np.log(SCALES[1])) for w in width]
    limits += [(size + np.log(1e-2), size + np.log(TALLEST)), (size + np.log(NOISE_FLOOR), size + np.log(10))]
    limits += [(-5, 8)] if rational else []
    low, high = np.array(limits).T

    def climb(at, steps):
        return minimize(loss, np.clip(at, low, high), jac=True, method="L-BFGS-B", bounds=limits,
                        options={"maxiter": steps, "ftol": 1e-6})

    first = min((climb(t, FIRST_STEPS) for t in starts), key=lambda r: r.fun)
    final = climb(first.x, STEPS)
    best = final.x
    _, beta, _, alpha, *_ = solve(best)
    return Model(config, best, z, alpha, beta, center, spread, -final.fun - len(y) / 2 * np.log(2 * np.pi))


def forward_folds(x: np.ndarray, y: np.ndarray, config: dict) -> tuple[float, list[Model]]:
    """Ten models on growing history, and the average RMSE each had on the block that followed."""
    edges = np.linspace(0, len(y), BLOCKS + 1).astype(int)
    models, errors, theta = [], [], None
    for a, b in zip(edges[1:-1], edges[2:], strict=True):
        model = fit(x[:a], y[:a], config, theta)
        theta = model.theta
        models.append(model)
        errors.append(np.sqrt(np.mean((model.predict(x[a:b]) - y[a:b])**2)))
    return float(np.mean(errors)), models


def average(models: list[Model], x: np.ndarray) -> np.ndarray:
    return np.mean([m.predict(x) for m in models], axis=0)
