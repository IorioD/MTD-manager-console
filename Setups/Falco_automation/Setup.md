# Context Analysis Automation
---

This folder contains: 
1. The [elements](FlaskAPI) implemented in flask needed to deploy the automation modules of the framework.
2. The description of the analysis performed to determine the [ML classifier](ML_Classifier) to use.
3. The [Risk analysis](Risk_Analysis) performed and the definition of the behavioural dataset used.
4. The json file of the [n8n](n8n_Workflow) orchestrator to manage the AI pipeline.

In the [FlaskAPI](FlaskAPI) folder there are the 3 elements used:
1. [falco_mtd_api](FlaskAPI/falco_mtd_api) in charge of rule lifecycle management (generation/regeneration/error tracing)
2. [falco_validator](FlaskAPI/falco-validator) in charge of the validation of the generated rules
3. [falco_applier](FlaskAPI/falco-applier) in charge of the application of the valid rule (before appliying the deployment, in ext applier change master ip at row 19)
