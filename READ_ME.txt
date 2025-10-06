****************
GENERAL FOLDER STRUCTURE

2_consumer_assam_PT_input.xlsx ----> 2 consumer input file, for easy model testing with limited consumer

p2p_MILP --> base paper formulation with some correction of typos in objective function (EBG to EBU) and binary indictaor in equation 12 (U to I)

p2p_MINLP --> changed objective to MINLP by replacing reservation prices with P2P clearing prices. [also, the same other corrections as in MILP formulation noted above]

Output --> folder where your output will be written

requirement.txt --> where your library requirements for Python listed

p2p_dashboard --> folder where outputs from each model formulation can be visualized in one stop. 
            --> It's a WIP still. can view one output.
            --> Will refine it later to be able to view multiple outputs at one go.

****************

TO CREATE VIRTUAL ENVIRONMENT to securely run your code

On Terminal in your IDE:

python -m venv .venv
./.venv/Scripts/activate
pip install --target ./.venv/Lib/site-packages/ -r requirements.txt






