'''
CRUD API com FastAPI, Swagger e Monitoramento Datadog

Instalação das dependências:
pip install fastapi uvicorn sqlalchemy pydantic ddtrace python-dotenv

Para rodar com Datadog:
DD_SERVICE=my-api DD_ENV=dev DD_VERSION=1.0.0 ddtrace-run uvicorn main:app --reload

Ou sem Datadog:
uvicorn main:app --reload
'''


<img width="1196" height="568" alt="image" src="https://github.com/user-attachments/assets/63863767-d379-43cb-8d7e-314dfa28c5d4" />


# 1. Criar requirements.txt
pip freeze > requirements.txt

# 2. Criar arquivo .env para configurações
cat > .env << 'EOF'
DD_SERVICE=product-api
DD_ENV=dev
DD_VERSION=1.0.0
DATABASE_URL=sqlite:///./products.db
EOF

# 3. Inicializar Git e fazer primeiro commit
git init
git add .
git commit -m "Initial commit: FastAPI CRUD with Datadog"

# 4. Ver estrutura final
tree -L 2 -a
# ou
ls -la
