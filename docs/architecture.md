# Architecture

The views follow the C4 model. They use Mermaid flowcharts with C4 labels, because the Mermaid C4 renderer overlaps labels on these diagrams.
Dark blue is a person, blue is part of this system, and gray is an external system.

## C4 level 1 system context

This view shows who sets the light and what is outside the Linux controller.

```mermaid
flowchart TB
    operator(["Operator<br/>[Person]<br/>Chooses the colors or starts the monitor"])
    controller["Cleware light controller<br/>[Software System]<br/>Runs on Linux"]
    agents["Local Claude and Codex clients<br/>[External System]<br/>Expose agent status and account limits"]
    abtop["abtop<br/>[External System]<br/>Caches Claude account limits"]
    light["Cleware USB-Ampel<br/>[External System]<br/>Runs the device firmware"]
    operator -- "Runs the controller or monitor<br/>[Terminal]" --> controller
    controller -- "Reads session status<br/>[CLI JSON and local socket]" --> agents
    controller -- "Reads cached limits<br/>[JSON file]" --> abtop
    controller -- "Sends channel reports<br/>[USB HID]" --> light
    classDef person fill:#08427b,color:#fff,stroke:#052e56
    classDef system fill:#1168bd,color:#fff,stroke:#0b4884
    classDef external fill:#999,color:#fff,stroke:#6b6b6b
    class operator person
    class controller system
    class agents,abtop,light external
```

## C4 level 2 container view

This view shows how the manual controller and the status monitor reach the light.
The monitor imports the device helpers of the CLI module. Neither keeps a project data store.

```mermaid
flowchart TB
    operator(["Operator<br/>[Person]<br/>Chooses the colors or starts the monitor"])
    subgraph host ["&nbsp;&nbsp;&nbsp;&nbsp;Cleware light controller<br/>&nbsp;&nbsp;&nbsp;&nbsp;[Software System]"]
        cli["Traffic light CLI<br/>[Container: Python]<br/>Builds one report per color"]
        monitor["Agent status monitor<br/>[Container: Python]<br/>Combines the four profile states"]
    end
    claude["Claude profiles<br/>[External System]<br/>Session state through the Claude CLI"]
    abtop["abtop<br/>[External System]<br/>Caches the Claude quota per profile"]
    codex["Codex App Server profiles<br/>[External System]<br/>Thread status and account limits"]
    kernel["Linux hidraw<br/>[External System]<br/>Routes reports to the USB device"]
    light["Cleware USB-Ampel<br/>[External System]<br/>Runs the device firmware"]
    operator -- "Starts monitoring<br/>[Terminal]" --> monitor
    operator -- "Runs commands<br/>[Terminal]" --> cli
    monitor -- "Imports the device helpers<br/>[Python]" --> cli
    monitor -- "Reads agent state<br/>[CLI JSON]" --> claude
    monitor -- "Reads cached limits<br/>[JSON file]" --> abtop
    monitor -- "Reads threads, goals, quota<br/>[Unix socket]" --> codex
    monitor -- "Writes color and blink<br/>[Device file]" --> kernel
    cli -- "Writes output reports<br/>[Device file]" --> kernel
    kernel -- "Sends channel reports<br/>[USB HID]" --> light
    classDef person fill:#08427b,color:#fff,stroke:#052e56
    classDef container fill:#438dd5,color:#fff,stroke:#2e6295
    classDef external fill:#999,color:#fff,stroke:#6b6b6b
    class operator person
    class cli,monitor container
    class claude,abtop,codex,kernel,light external
```
