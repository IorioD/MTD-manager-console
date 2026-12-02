# Context Analysis Automation
---

This folder contains: 
1. The [elements](FlaskAPI) implemented in flask are needed to deploy the automation modules of the framework (using the command `kubectl apply -f deployment.yaml` by defaiult installed in the `falco` namespace).
2. The description of the analysis performed to determine the [ML classifier](ML_Classifier) to use.
3. The [Risk analysis](Risk_Analysis) performed and the definition of the behavioural dataset used.
4. The json file of the [n8n](n8n_Workflow) orchestrator to manage the AI pipeline.

In the [FlaskAPI](FlaskAPI) folder there are the 3 elements used:
1. [falco-rule-generator](FlaskAPI/falco-rule-generator) in charge of rule lifecycle management (generation/regeneration/error tracing)
2. [falco_validator](FlaskAPI/falco-validator) in charge of the validation of the generated rules
3. [falco_applier](FlaskAPI/falco-applier) in charge of the application of the valid rule (before applying the deployment, in [external applier](FlaskAPI/falco-applier/external-applier.yaml) change the master IP at row 19 with yours)

![Alt text](../../img/Automation.png "auto")
