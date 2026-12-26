from unittest.mock import patch
import launch_chrome as launcher


def test_reuse_chrome_only() -> None:
    with patch.object(launcher,"ready",return_value=True), patch.object(
        launcher,"chrome_path",return_value="chrome.exe"), patch.object(launcher.subprocess,"Popen") as run:
        launcher.launch()
        run.assert_called_once_with(["chrome.exe","--new-tab","http://127.0.0.1:8765/"])


def test_launch_shop_after_start() -> None:
    with patch.object(launcher,"ready",side_effect=[False,True]), patch.object(
        launcher,"chrome_path",return_value="chrome.exe"), patch.object(launcher.subprocess,"Popen") as run:
        launcher.launch(True)
        assert run.call_count==2
        assert run.call_args_list[0].args[0][1].endswith("local_demo.py")
        run.assert_called_with(["chrome.exe","--new-tab","http://127.0.0.1:8765/practice/demo.html"])
