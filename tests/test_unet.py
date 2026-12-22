import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("scipy")

from meghdristi.models import unet  # noqa: E402


def test_the_network_keeps_the_map_size_and_starts_by_changing_nothing():
    net = unet.UNet(inputs=5, outputs=2, width=8)
    out = net(torch.randn(3, 5, 33, 47))  # sides that are not multiples of 8
    assert out.shape == (3, 2, 33, 47)
    assert torch.all(out == 0)


def test_tweedie_loss_is_lowest_at_the_observed_amount():
    f = torch.log(torch.tensor([2.0, 5.0, 9.0]))
    loss = unet.tweedie(f, torch.tensor(5.0))
    assert loss.argmin() == 1


def test_masked_pixels_do_not_train_the_network():
    torch.manual_seed(0)
    days, height, width = 24, 16, 16
    daily = torch.randn(days, 1, height, width)
    inputs = unet.Inputs(daily, torch.zeros(1, height, width), torch.zeros(days, 2))
    target = daily.clone()
    keep = np.zeros((height, width), dtype=bool)
    keep[:, :8] = True
    train, val = np.arange(16), np.arange(16, 24)
    first, _ = unet.fit(inputs, target, keep, train, val, unet.squared_error, max_epochs=2)
    spoiled = target.clone()
    spoiled[..., 8:] = 100.0  # outside the mask
    second, _ = unet.fit(inputs, spoiled, keep, train, val, unet.squared_error, max_epochs=2)
    for a, b in zip(first.state_dict().values(), second.state_dict().values(), strict=True):
        assert torch.allclose(a, b)


def test_on_grid_puts_points_back_and_leaves_the_rest_empty():
    mask = np.array([[True, False], [False, True]])
    out = unet.on_grid(np.array([[1.0, 2.0]], dtype=np.float32), mask)
    assert out[0, 0, 0] == 1.0 and out[0, 1, 1] == 2.0
    assert np.isnan(out[0, 0, 1]) and np.isnan(out[0, 1, 0])


def test_training_on_crops_still_keeps_the_whole_map_for_prediction():
    days, height, width = 24, 24, 32
    daily = torch.randn(days, 1, height, width)
    inputs = unet.Inputs(daily, torch.zeros(1, height, width), torch.zeros(days, 2))
    keep = np.ones((height, width), dtype=bool)
    net, _ = unet.fit(inputs, daily.clone(), keep, np.arange(16), np.arange(16, 24), unet.squared_error,
                      max_epochs=2, width=8, crop=(16, 16))  # fmt: skip
    assert unet.predict(net, inputs, np.arange(3)).shape == (3, 1, height, width)
