from g4f.client import Client


# message we want to transfer to be processed by llm model. its good to be able to set it some easy to access ui element
message = "description of what to do"

# if we want to process not only message but a text file we use this variable. its good to be able to change it from settings or some easy to access ui element
file_path = f""

# if file exist and not empty we put its content in this variable
file_contents = ""
try:
    with open(file_path, 'r') as file:
        file_contents = file.read()
except FileNotFoundError:
    # lets pass this error to obsidian if file not specified to be able to see it from obsidian
    print("The file was not found. Please check the file path.")
except Exception as e:
    # lets pass this error to obsidian if file not specified to be able to see it from obsidian
    print(f"An error occurred: {e}")

# available models from the service we use. i would like to be able to set it some easy to access ui element from dropdown
# bestModel is subset of models that can be changed from obsidian and it need to be able to choose what variable to use to choose models from
models = [ 'gpt-4', 'gpt-4-turbo', 'gpt-4o', 'gpt-4o-mini', 'o1-preview', 'o1-mini', 'gigachat', 'llama-2-7b', 'llama-3-8b', 'llama-3.1-8b', 'llama-3.1-70b', 'llama-3.1-405b', 'llama-3.2-11b', 'llama-3.3-70b', 'mixtral-7b', 'mixtral-8x7b', 'mistral-nemo', 'mistral-large', 'hermes-2-dpo', 'hermes-2-pro', 'hermes-3', 'gemini', 'gemini-flash', 'gemini-pro', 'gemma-2b', 'claude-3-haiku', 'claude-3-sonnet', 'claude-3-opus', 'claude-3.5-sonnet', 'reka-core', 'blackboxai', 'blackboxai-pro', 'command-r-plus', 'command-r', 'qwen', 'qwen-1.5-7b', 'qwen-2-72b', 'qwen-2.5-72b', 'qwen-2.5-coder-32b', 'qwq-32b', 'pi', 'deepseek-chat', 'deepseek-coder', 'wizardlm-2-8x22b', 'openchat-3.5', 'grok-beta', 'sonar-online', 'sonar-chat', 'nemotron-70b', 'openhermes-2.5', 'lfm-40b', 'german-7b', 'zephyr-7b', 'neural-7b', 'p1', 'dbrx-instruct', 'evil', 'midijourney', 'turbo', 'unity', 'rtist']
bestModels = [ 'gpt-4', 'gpt-4-turbo', 'gpt-4o', 'gpt-4o-mini', 'o1-preview', 'o1-mini', 'gemini', 'gemini-flash', 'gemini-pro', 'claude-3-haiku', 'claude-3-sonnet', 'claude-3-opus', 'claude-3.5-sonnet', 'grok-beta']
# actually chosen model its good to be able to set it some easy to access ui element
model = "gpt-4o"

# if file_contents is not empty we need to be able to specify what this text is about. it need to be able to select from obsidian ui element to choose what textType to use to choose text type from
textTypes = ["transcript", "code"]
# actual tex type variable
textType = textTypes[0]
# if file_contents is not empty we use variable textInFile to sum text type and text from file
textInFile = ""
if file_contents:
    textInFile = "; " + textType + ":" + file_contents

# languages list to be able to choose to recieve answer from llm
languages = ["russian", "english"]
# actual language variable. it need to be able to select from obsidian ui element to choose what language to use
language = languages[1]
# language prompt specification
languagePrompt= " always answer in " + language
# actual message
messages = {"role": "user", "content": message + textInFile + languagePrompt}

# llm quarry - whis is what give us an answer
client = Client()
response = client.chat.completions.create(
    model=model,
    messages=[messages],
    # Add any other necessary parameters
)
# answer from chosen model
ModelResponce = response.choices[0].message.content
print(ModelResponce)