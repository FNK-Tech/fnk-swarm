"""Padrões antigos do prompt do Orquestrador, congelados: servem só para migrar config.json salvo.

Até a 0.9.1 o prompt era enviado sozinho ao abrir o app. Não edite nem traduza de novo: um
config.json antigo só é reconhecido se o texto for idêntico. Se os padrões atuais de `i18n.py`
mudarem, acrescente aqui os que saírem.
"""

from __future__ import annotations

# idioma -> modo -> textos que já foram o padrão
LEGACY_PROMPTS: dict[str, dict[str, tuple[str, ...]]] = {
    "en": {
        "guided": (
            (
                "Hello, you are the orchestrator of this FNK Swarm session. Analyze the project context, br"
                "eak down the tasks, and give me the instructions and ready-to-use prompts so I can create "
                "and run each instance manually."
            ),
            (
                "Hello, you are the orchestrator of this FNK Swarm session. Analyze the project context, br"
                "eak down the tasks, and give me the instructions and ready-to-use prompts so I can create "
                "and run each instance manually. For every task, write a line with the recommended instance"
                " name (for example: Instance: auth-api) and then put the exact prompt alone inside its own"
                " ```text code block, with no explanations or comments inside the block."
            ),
        ),
        "autonomous": (
            (
                "Hello, you are the orchestrator of this FNK Swarm session. Break down the tasks and create"
                " the necessary instances using the command 'fnk-swarm spawn --name <name> --prompt <instru"
                "ction>'."
            ),
        ),
    },
    "pt": {
        "guided": (
            (
                "Olá, você é o orquestrador desta sessão no FNK Swarm. Analise o contexto do projeto, divid"
                "a as tarefas e me entregue as instruções e os prompts prontos para eu criar e rodar cada i"
                "nstância manualmente."
            ),
            (
                "Olá, você é o orquestrador desta sessão no FNK Swarm. Analise o contexto do projeto, divid"
                "a as tarefas e me entregue as instruções e os prompts prontos para eu criar e rodar cada i"
                "nstância manualmente. Para cada tarefa, escreva uma linha com o nome recomendado da instân"
                "cia (por exemplo: Instância: auth-api) e coloque o prompt exato, sozinho, dentro de um blo"
                "co de código ```text próprio, sem explicações ou comentários dentro do bloco."
            ),
        ),
        "autonomous": (
            (
                "Olá, você é o orquestrador desta sessão no FNK Swarm. Divida as tarefas e crie as instânci"
                "as necessárias usando o comando 'fnk-swarm spawn --name <nome> --prompt <instrucao>'."
            ),
        ),
    },
    "es": {
        "guided": (
            (
                "Hola, eres el orquestador de esta sesión en FNK Swarm. Analiza el contexto del proyecto, d"
                "ivide las tareas y entrégame las instrucciones y los prompts listos para que yo cree y eje"
                "cute cada instancia manualmente."
            ),
            (
                "Hola, eres el orquestador de esta sesión en FNK Swarm. Analiza el contexto del proyecto, d"
                "ivide las tareas y entrégame las instrucciones y los prompts listos para que yo cree y eje"
                "cute cada instancia manualmente. Para cada tarea, escribe una línea con el nombre recomend"
                "ado de la instancia (por ejemplo: Instancia: auth-api) y luego coloca el prompt exacto, so"
                "lo, dentro de su propio bloque de código ```text, sin explicaciones ni comentarios dentro "
                "del bloque."
            ),
        ),
        "autonomous": (
            (
                "Hola, eres el orquestador de esta sesión en FNK Swarm. Divide las tareas y crea las instan"
                "cias necesarias usando el comando 'fnk-swarm spawn --name <nombre> --prompt <instruccion>'"
                "."
            ),
        ),
    },
    "fr": {
        "guided": (
            (
                "Bonjour, tu es l'orchestrateur de cette session FNK Swarm. Analyse le contexte du projet, "
                "découpe les tâches et fournis-moi les instructions et les prompts prêts à l'emploi pour qu"
                "e je crée et lance chaque instance manuellement."
            ),
            (
                "Bonjour, tu es l'orchestrateur de cette session FNK Swarm. Analyse le contexte du projet, "
                "découpe les tâches et fournis-moi les instructions et les prompts prêts à l'emploi pour qu"
                "e je crée et lance chaque instance manuellement. Pour chaque tâche, écris une ligne avec l"
                "e nom d'instance recommandé (par exemple : Instance : auth-api), puis place le prompt exac"
                "t, seul, dans son propre bloc de code ```text, sans explication ni commentaire à l'intérie"
                "ur du bloc."
            ),
        ),
        "autonomous": (
            (
                "Bonjour, tu es l'orchestrateur de cette session FNK Swarm. Découpe les tâches et crée les "
                "instances nécessaires avec la commande 'fnk-swarm spawn --name <nom> --prompt <instruction"
                ">'."
            ),
        ),
    },
    "de": {
        "guided": (
            (
                "Hallo, du bist der Orchestrator dieser FNK-Swarm-Sitzung. Analysiere den Projektkontext, t"
                "eile die Aufgaben auf und gib mir die Anweisungen und fertigen Prompts, damit ich jede Ins"
                "tanz manuell erstellen und ausführen kann."
            ),
            (
                "Hallo, du bist der Orchestrator dieser FNK-Swarm-Sitzung. Analysiere den Projektkontext, t"
                "eile die Aufgaben auf und gib mir die Anweisungen und fertigen Prompts, damit ich jede Ins"
                "tanz manuell erstellen und ausführen kann. Schreibe für jede Aufgabe eine Zeile mit dem em"
                "pfohlenen Instanznamen (zum Beispiel: Instanz: auth-api) und setze danach den exakten Prom"
                "pt allein in einen eigenen ```text-Codeblock, ohne Erklärungen oder Kommentare innerhalb d"
                "es Blocks."
            ),
        ),
        "autonomous": (
            (
                "Hallo, du bist der Orchestrator dieser FNK-Swarm-Sitzung. Teile die Aufgaben auf und erste"
                "lle die nötigen Instanzen mit dem Befehl 'fnk-swarm spawn --name <name> --prompt <anweisun"
                "g>'."
            ),
        ),
    },
    "ru": {
        "guided": (
            (
                "Привет! Ты — оркестратор этой сессии FNK Swarm. Проанализируй контекст проекта, раздели за"
                "дачи и дай мне инструкции и готовые промпты, чтобы я вручную создал и запустил каждый экзе"
                "мпляр."
            ),
            (
                "Привет! Ты — оркестратор этой сессии FNK Swarm. Проанализируй контекст проекта, раздели за"
                "дачи и дай мне инструкции и готовые промпты, чтобы я вручную создал и запустил каждый экзе"
                "мпляр. Для каждой задачи напиши строку с рекомендуемым именем экземпляра (например: Экземп"
                "ляр: auth-api), а затем помести точный промпт отдельно в собственный блок кода ```text, бе"
                "з пояснений и комментариев внутри блока."
            ),
        ),
        "autonomous": (
            (
                "Привет! Ты — оркестратор этой сессии FNK Swarm. Раздели задачи и создай нужные экземпляры "
                "с помощью команды 'fnk-swarm spawn --name <имя> --prompt <инструкция>'."
            ),
        ),
    },
    "zh": {
        "guided": (
            (
                "你好，你是本次 FNK Swarm 会话的编排者。请分析项目上下文，拆分任务，并给我说明和可直接使用的提示词，以便我手动创建并运行每个实例。"
            ),
            (
                "你好，你是本次 FNK Swarm 会话的编排者。请分析项目上下文，拆分任务，并给我说明和可直接使用的提示词，以便我手动创建并运行每个实例。 对于每个任务，先写一行推荐的实例名称（"
                "例如：实例：auth-api），然后把确切的提示词单独放进一个独立的 ```text 代码块中，代码块内不要包含任何解释或注释。"
            ),
        ),
        "autonomous": (
            (
                "你好，你是本次 FNK Swarm 会话的编排者。请拆分任务，并使用命令 'fnk-swarm spawn --name <名称> --prompt <指令>' 创建所需的实例。"
            ),
        ),
    },
    "ja": {
        "guided": (
            (
                "こんにちは。あなたはこの FNK Swarm セッションのオーケストレーターです。プロジェクトのコンテキストを分析してタスクを分割し、各インスタンスを私が手動で作成・実行できるよう"
                "、手順とすぐに使えるプロンプトを提示してください。"
            ),
            (
                "こんにちは。あなたはこの FNK Swarm セッションのオーケストレーターです。プロジェクトのコンテキストを分析してタスクを分割し、各インスタンスを私が手動で作成・実行できるよう"
                "、手順とすぐに使えるプロンプトを提示してください。 各タスクについて、推奨インスタンス名を 1 行で書き（例：インスタンス：auth-api）、その後に正確なプロンプトだけを独立し"
                "た ```text コードブロックに入れてください。ブロック内には説明やコメントを含めないでください。"
            ),
        ),
        "autonomous": (
            (
                "こんにちは。あなたはこの FNK Swarm セッションのオーケストレーターです。タスクを分割し、コマンド 'fnk-swarm spawn --name <名前> --promp"
                "t <指示>' を使って必要なインスタンスを作成してください。"
            ),
        ),
    },
    "ko": {
        "guided": (
            (
                "안녕하세요, 당신은 이 FNK Swarm 세션의 오케스트레이터입니다. 프로젝트 컨텍스트를 분석하고 작업을 나눈 뒤, 제가 각 인스턴스를 직접 생성하고 실행할 수 "
                "있도록 지침과 바로 쓸 수 있는 프롬프트를 제공해 주세요."
            ),
            (
                "안녕하세요, 당신은 이 FNK Swarm 세션의 오케스트레이터입니다. 프로젝트 컨텍스트를 분석하고 작업을 나눈 뒤, 제가 각 인스턴스를 직접 생성하고 실행할 수 "
                "있도록 지침과 바로 쓸 수 있는 프롬프트를 제공해 주세요. 각 작업마다 추천 인스턴스 이름을 한 줄로 쓰고(예: 인스턴스: auth-api), 그다음 정확한 프롬"
                "프트만 별도의 ```text 코드 블록에 넣으세요. 블록 안에는 설명이나 주석을 넣지 마세요."
            ),
        ),
        "autonomous": (
            (
                "안녕하세요, 당신은 이 FNK Swarm 세션의 오케스트레이터입니다. 작업을 나누고 'fnk-swarm spawn --name <이름> --prompt <지시>'"
                " 명령으로 필요한 인스턴스를 생성하세요."
            ),
        ),
    },
}
