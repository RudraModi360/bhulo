"""Windows notification utility."""

import os
import subprocess
from loguru import logger

def send_window_notification(title: str, message: str) -> bool:
    """
    Send a Windows toast notification using PowerShell.
    This avoids external dependencies like win10toast.
    """
    if os.name != "nt":
        logger.warning("Notifications only supported on Windows")
        return False

    # Escape quotes for PowerShell
    title_escaped = title.replace('"', '`"')
    message_escaped = message.replace('"', '`"')

    # PowerShell command to show a toast notification
    # We use a simple approach that doesn't require BurntToast module
    ps_script = f"""
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null
    
    $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
    $toastXml = [Windows.Data.Xml.Dom.XmlDocument]::new()
    $toastXml.LoadXml($template.GetXml())
    
    $toastTextElements = $toastXml.GetElementsByTagName("text")
    $toastTextElements.Item(0).AppendChild($toastXml.CreateTextNode("{title_escaped}")) | Out-Null
    $toastTextElements.Item(1).AppendChild($toastXml.CreateTextNode("{message_escaped}")) | Out-Null
    
    $toast = [Windows.UI.Notifications.ToastNotification]::new($toastXml)
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("nanobot").Show($toast)
    """

    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            check=True,
            capture_output=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        return True
    except Exception as e:
        logger.error(f"Failed to send Windows notification: {e}")
        return False

if __name__ == "__main__":
    # Test notification
    send_window_notification("nanobot", "Notification system is working!")
