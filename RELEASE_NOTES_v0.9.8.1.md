# v0.9.8.1 — Hotfix #1

Fixed dual-device interface rendering and connection status reporting. Improved toolbar controls, system monitoring and independent device management.

Source changes explicitly show pages reparented from hidden stacked widgets and constrain device banners. Console icons match; independent disconnect buttons and globes are provided. Secondary hostnames are retrieved when shell access permits.

Limitations: if Device 1 disconnects first, Device 2 stays connected in the dual layout; automatic promotion is not implemented. Reconnect Device 1 or disconnect Device 2 to return to the original layout. System monitor remains container-based. GUI and live SSH testing pending.
