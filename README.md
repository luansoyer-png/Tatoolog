# Tatoolog — Sistema de Gestão Comercial e Operacional para Estúdio de Tatuagem e Piercing

O **Tatoolog** é um software desktop profissional, completo e robusto, desenvolvido sob medida para a gestão integral de estúdios de tatuagem e body piercing. O sistema opera de forma **100% offline**, garantindo total privacidade, conformidade com a LGPD (Lei Geral de Proteção de Dados) e independência de conexão com a internet.

---

## 1. Tecnologias Utilizadas

- **Linguagem:** Python 3.11+
- **Interface Gráfica:** PySide6 (Qt 6) com renderização acelerada e tema escuro moderno comercial
- **Banco de Dados Local:** SQLite com integridade referencial ativa (`PRAGMA foreign_keys=ON`)
- **Mapeamento Objeto-Relacional (ORM):** SQLAlchemy 2.0+
- **Segurança e Criptografia:** Hash seguro com `bcrypt` (12 rounds) e proteção contra ataques de força bruta
- **Gráficos Financeiros:** Matplotlib integrado nativamente aos widgets Qt (`FigureCanvasQTAgg`)
- **Relatórios Executivos em PDF:** ReportLab Platypus com layout timbrado do estúdio
- **Planilhas Eletrônicas:** OpenPyXL com formatação monetária e auto-ajuste de colunas
- **Distribuição Windows:** Compilado como executável nativo `.exe` via PyInstaller

---

## 2. Estrutura do Projeto

```text
Tatoolog/
├── main.py                     # Ponto de entrada do sistema
├── Iniciar_Tatoolog.bat        # Inicializador rápido com 1 clique para Windows
├── test_tatoolog.py            # Bateria de testes automatizados de integração
├── README.md                   # Documentação técnica e operacional
├── dist/
│   └── Tatoolog/
│       └── Tatoolog.exe        # Executável portátil compilado para Windows
├── data/
│   ├── tatoolog.db             # Banco de dados relacional SQLite
│   ├── attachments/            # Armazenamento seguro de fotos e documentos
│   └── backups/                # Backups compactados .ZIP com carimbo de data/hora
└── src/
    ├── config.py               # Constantes, diretórios e definições de permissões
    ├── auth/
    │   ├── security.py         # Criptografia, auditoria e bloqueio de força bruta
    │   └── session.py          # Sessão global de usuário autenticado
    ├── database/
    │   ├── connection.py       # Pool de conexões e rotina de inicialização do banco
    │   └── models.py           # Modelos de dados relacionais
    ├── reports/
    │   ├── pdf_generator.py    # Gerador de relatórios timbrados em PDF (ReportLab)
    │   └── excel_generator.py  # Gerador de planilhas formatadas (.xlsx)
    ├── backup/
    │   └── backup_manager.py   # Gerenciador de criação e restauração de backups .zip
    └── ui/
        ├── theme.py            # Folha de estilos QSS (Design escuro moderno)
        ├── main_window.py      # Janela principal com menu lateral e barra superior
        ├── components/
        │   └── kpi_card.py     # Componente visual para métricas e indicadores
        ├── dialogs/
        │   ├── login_dialog.py               # Autenticação e 1º acesso administrativo
        │   ├── change_password_dialog.py      # Alteração de senha
        │   ├── client_dialog.py               # Cadastro/edição de clientes (LGPD)
        │   ├── employee_dialog.py             # Cadastro/edição de funcionários
        │   ├── roles_permission_dialog.py     # Permissões granulares por cargo
        │   ├── service_catalog_dialog.py      # Serviços e procedimentos
        │   ├── material_dialog.py             # Insumos e materiais
        │   ├── material_movement_dialog.py    # Entrada/saída de materiais
        │   ├── jewelry_dialog.py              # Joias de body piercing
        │   ├── jewelry_movement_dialog.py     # Venda balcão / entrada de joias
        │   ├── appointment_dialog.py          # Agendamentos com prevenção de conflitos
        │   ├── service_record_dialog.py       # Ficha técnica com baixa de estoque e comissão
        │   ├── financial_transaction_dialog.py# Lançamentos de receitas e despesas
        │   └── consent_document_dialog.py     # Emissão de termos de consentimento
        └── views/
            ├── dashboard_view.py       # Painel de controle com KPIs e gráfico
            ├── clients_view.py         # Gestão de clientes e linha do tempo
            ├── services_record_view.py # Histórico geral de procedimentos
            ├── agenda_view.py          # Calendário diário, semanal e mensal
            ├── materials_view.py       # Controle de insumos e alertas
            ├── jewelry_view.py         # Controle e venda de joias
            ├── financial_view.py       # Contas a pagar/receber e fluxo de caixa
            ├── commissions_view.py     # Fechamento e repasse de comissões
            ├── services_catalog_view.py# Catálogo geral de serviços
            ├── employees_view.py       # Funcionários e cargos
            ├── documents_view.py       # Termos de responsabilidade e menores
            ├── reports_view.py         # Exportação PDF e Excel
            └── settings_view.py        # Configurações do estúdio e backups
```

---

## 3. Módulos Implementados

### 1. Sistema de Login e Segurança Avançada
- **Primeiro Acesso:** Se o banco for novo, o sistema detecta a ausência de administradores e abre o formulário de primeiro acesso, exigindo o cadastro do usuário mestre e senha segura.
- **Armazenamento Seguro:** Senhas criptografadas com `bcrypt` (salts aleatórios e 12 rounds de derivação).
- **Proteção contra Força Bruta:** Bloqueio temporário configurável da conta (padrão: 5 tentativas erradas = bloqueio de 15 minutos).
- **Trilha de Auditoria:** Registro detalhado de logs (`audit_logs`) com data/hora de login, alterações cadastrais, movimentações e operações financeiras.
- **Controle de Acesso Baseado em Funções (RBAC):** Permissões granulares configuráveis individualmente para cada cargo ou usuário.

### 2. Cadastro e Ficha de Funcionários
- Registro completo: Nome, CPF, Telefone, E-mail, Endereço, Data de Nascimento, Contratação, Cargo, Especialidade, Comissão individual (%), Salário fixo, Login e Senha.
- Cargos integrados: Administrador, Gerente, Recepcionista, Tatuador, Piercer, Estoquista, Financeiro e cargos customizados ilimitados.
- Tela de gerenciamento de permissões permitindo marcar individualmente quais módulos cada perfil tem autorização de visualizar e alterar.

### 3. Gestão Completa de Clientes & LGPD
- Dados cadastrais: Nome, CPF, Data de Nascimento, Telefone, WhatsApp, E-mail, Endereço, Contato de Emergência e Observações particulares.
- **Proteção de Dados Sensíveis:** Campo isolado com alerta visual para informações médicas declaradas (alergias a látex/tintas/anestésicos, diabetes, hemofilia, queloides, cardiopatias).
- **Ficha Individual do Cliente:** Linha do tempo completa contendo todos os atendimentos já realizados pelo cliente, total já investido no estúdio, termos de consentimento assinados e anexos.

### 4. Ficha Técnica de Procedimentos & Atendimentos
- Seleção de cliente, artista/piercer responsável e procedimento (Tatuagem, Piercing, Troca de joia, Manutenção, Retoque, etc.).
- **Desconto Automático de Estoque:** Lançamento de insumos utilizados (agulhas, luvas, tintas, descartáveis) que são debitados do estoque na hora.
- **Vínculo de Joias:** Seleção de joia utilizada em procedimentos de piercing com baixa automática.
- **Cálculo Automático de Divisão Financeira:** Calcula a comissão do artista e o valor líquido que pertence ao estúdio em tempo real.
- **Anexo de Fotografias:** Permite anexar fotos do resultado final que são armazenadas na pasta de dados do sistema.
- **Integração Financeira Direta:** Gera automaticamente uma receita paga no módulo financeiro.

### 5. Controle de Estoque de Materiais & Insumos
- Categorias: Agulhas, Cartuchos, Tintas, Luvas, Máscaras, Higienização, Descartáveis, Equipamentos e Outros.
- Gestão de Lote e Data de Validade para conformidade sanitária (ANVISA/Vigilância Sanitária).
- Alertas visuais automáticos de **Estoque Baixo** e **Validade Próxima** (menos de 30 dias).
- Histórico completo de movimentações (Entrada, Saída, Ajuste e Consumo em Serviço).
- Opção para gerar automaticamente a despesa financeira na compra de materiais.

### 6. Estoque e Venda de Joias para Piercing
- Campos técnicos: Categoria (Labret, Argola, Barbell, Nostril, Septum, Microdermal, Clicker), Material (Titânio ASTM F136, G23, Aço 316L, Ouro), Espessura (Gauge), Comprimento/Diâmetro e Tipo de Rosca (Interna, Push-fit, Externa).
- **Venda Balcão:** Venda rápida de joias no balcão que desconta o item do estoque e lança a receita no caixa automaticamente.
- Análise de margem de lucro por peça.

### 7. Módulo Financeiro & Fluxo de Caixa
- Segregação de **Receitas** (Tatuagem, Piercing, Venda de Joias, Sinais) e **Despesas** (Materiais, Joias, Aluguel, Água, Luz, Internet, Marketing, Salários, Comissões).
- Contas a Pagar e Contas a Receber com controle de vencimentos e status (PAGO, PENDENTE, ATRASADO).
- Suporte a parcelamentos de despesas e receitas.
- Indicadores em tempo real: Faturamento Bruto, Total de Despesas, Lucro Líquido e **Ticket Médio** por atendimento.

### 8. Gestão e Fechamento de Comissões
- Permite configurar comissão percentual por funcionário ou por serviço.
- Painel para consultar comissões pendentes por período e profissional.
- **Prevenção de Duplicidade Contábil:** Botão de fechamento que quita as comissões pendentes dos serviços e lança uma única despesa contábil consolidada no financeiro.

### 9. Agenda Integrada com Prevenção de Conflitos
- Visualização por dia, semana ou mês.
- Registro de data, horário de início, término e sinal de entrada.
- **Algoritmo de Verificação de Conflitos:** Detecta se o mesmo profissional já possui atendimento agendado naquele horário, alertando o usuário e permitindo exceções autorizadas.
- Conversão direta de agendamento em atendimento realizado com 1 clique.

### 10. Documentos Legais, Termos LGPD e Menores de Idade
- Modelos editáveis inclusos:
  1. Termo de Consentimento para Tatuagem
  2. Termo de Consentimento para Body Piercing
  3. Autorização de Uso de Imagem e Direitos Autorais
  4. Termo Integrado
- **Regras para Menores:** Campos obrigatórios de identificação do Responsável Legal (Nome e CPF) em conformidade com o Estatuto da Criança e do Adolescente (ECA).
- Armazenamento de termos assinados (PDF escaneado ou foto) e exportação timbrada em PDF.

### 11. Relatórios Executivos em PDF e Excel
- Gerador ReportLab que produz relatórios estilizados em PDF (Financeiro, Procedimentos, Clientes, Funcionários, Comissões, Estoque e Agenda).
- Gerador OpenPyXL que exporta planilhas formatadas (`.xlsx`) com colunas ajustadas e formatação monetária.

### 12. Backup e Segurança dos Dados
- Criação de backup manual para qualquer diretório ou pendrive.
- Arquivo compactado `.ZIP` contendo a base SQLite íntegra e todos os anexos/documentos digitalizados.
- Rotina de restauração segura que realiza um snapshot preventivo antes de restaurar.

---

## 4. Como Executar

### Opção 1: Executável Windows (.exe)
Basta dar dois cliques no arquivo:
```text
Tatoolog\dist\Tatoolog\Tatoolog.exe
```
ou através do inicializador:
```text
Tatoolog\Iniciar_Tatoolog.bat
```

### Opção 2: Pelo Código-Fonte Python
No diretório `Tatoolog`:
```bash
python main.py
```

---

## 5. Primeiro Acesso
No primeiro acesso, a tela de configuração inicial será aberta automaticamente:
- Defina o **Nome do Administrador**
- Defina o **Login** (padrão: `admin`)
- Defina uma **Senha Segura** (mínimo de 6 caracteres)
O sistema criará a conta master com permissões completas e abrirá o Dashboard imediatamente.

