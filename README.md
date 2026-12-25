# Sensia Ventures Group Dashboard and CLI-Based Chatbot

This application helps the marketing department to see what actions can be done by the current trends based on the three Excel files.

## Steps 
### 1. Install dependencies
After downloading this folder; firstly, add Excel files in the data/raw/ directory so there will be a dataset source. Then, create a virtual environment using "python3 -m venv .venv" command in the CLI of the root of the project. Then, activate the virtual environment using "source .venv/bin/activate" to install dependencies in this isolated environment. Finally, enter this command: "pip install -r requirements.txt" in the terminal. Make sure pip is installed on your machine. Since there was limited time, containerization of the project was impossible; so you would need to enter your own free Groq API key and pasting it into your own created .env file (template .env.example is available)

### 2. Show the dashboard 
Run "streamlit run app.py" in the terminal to run the instance of the analytical dashboard. Enter http://localhost:8501 on the browser of your choice to open the dashboard.

### 3. Run the assistant
Run "python assistant.py" on the same terminal so the Groq assistant will concurrently have an idea of the dashboard during the same instance. You will be greeted with "Ask a question, or type /refresh [workbook.xlsx] or /quit." Logs of the chats will be saved in logs/ directory.
