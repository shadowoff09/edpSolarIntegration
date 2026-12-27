# Plano de Implementação: Gestão de Sessão MQTT e Renovação de Credenciais AWS

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Melhorar a estabilidade a longo prazo da ligação AWS IoT MQTT, eliminando a desconexão forçada periódica a cada 100 minutos e introduzindo renovação inteligente de credenciais IAM com reconexão reativa resiliente.

**Architecture:**
- Remover o contador manual `self.mqttRefresh` de desconexão artificial a cada 100 min em `periodic_task`.
- Implementar renovação preventiva de credenciais Cognito/IAM antes da expiração (com timestamp absoluto e margem de segurança de 5 minutos, e tentativas repetidas com backoff em caso de erro de rede).
- Melhorar o callback de desconexão MQTT (`custom_disconnect_callback`) e o tratamento de erros em publicações para atualizar as credenciais IAM ativas e reconectar de forma assíncrona/segura sem duplicar threads.

**Tech Stack:** Python 3.13, AWSIoTPythonSDK, Boto3 (Cognito IDP / Identity), asyncio, unittest.

## Global Constraints
- Manter thread-safety com `self._lock` ao aceder/modificar `self.access_key`, `self.secret_key`, `self.session_token`.
- Não interferir com as mensagens periódicas de ativação `activate_msg` enviadas de 10 em 10 segundos aos medidores.
- Não introduzir bloqueios no loop do Home Assistant.

## Review Focus
1. Se a renovação de credenciais falhar (ex: sem internet), a tarefa de background deve agendar uma nova tentativa a curto prazo (ex: 30s) em vez de desistir.
2. Ao expirar o Session Token, o cliente MQTT deve receber as novas credenciais via `configureIAMCredentials` antes de qualquer tentativa de reconexão.
3. Se o broker AWS IoT fechar a ligação com código de retorno != 0, o callback deve reautenticar/reconfigurar e reconectar.
4. Paragem limpa (`stop()`) deve cancelar o agendamento de refresh e reconexão sem erros.

---

### Task 1: Renovação de Credenciais AWS com Timestamp Absoluto e Retry Seguro

**Files:**
- Modify: `custom_components/edp_solar/edp_solar_api.py`
- Test: `tests/test_aws_credentials_refresh.py`

**Interfaces:**
- `EdpSolarApi.async_refresh_credentials()` -> renova auth Cognito, obtém novas credenciais temporárias do AWS Cognito Identity, atualiza `self._mqtt_client.configureIAMCredentials` e guarda `self._credentials_expire_at`.
- `EdpSolarApi.periodic_cognito()` -> dorme até faltarem 300 segundos para `_credentials_expire_at`, com retry em caso de falha.

- [ ] **Step 1: Escrever testes unitários para cálculo de tempo de expiração e refresh**
- [ ] **Step 2: Executar testes e verificar falha**
- [ ] **Step 3: Implementar rastreamento de expiração e rotina de refresh**
- [ ] **Step 4: Executar testes e validar aprovação**
- [ ] **Step 5: Commit das alterações**

---

### Task 2: Eliminar Desconexão Periódica Forçada e Melhorar Reconexão Reativa

**Files:**
- Modify: `custom_components/edp_solar/edp_solar_api.py`
- Test: `tests/test_aws_credentials_refresh.py`

**Interfaces:**
- `EdpSolarApi.periodic_task()` -> mantém apenas a checagem de staleness e publicação de requisições a cada 10s; remove `self.mqttRefresh >= self.mqttRefreshPeriod`.
- `EdpSolarApi.custom_disconnect_callback(client, userdata, rc)` -> em desconexão inesperada, dispara tarefa de reconexão com credenciais renovadas caso tenham expirado.

- [ ] **Step 1: Escrever testes para reconexão reativa e remoção de ciclo forçado**
- [ ] **Step 2: Executar testes e verificar falha**
- [ ] **Step 3: Implementar reconexão reativa limpa em `edp_solar_api.py`**
- [ ] **Step 4: Executar suite completa de testes**
  Executar: `python -m unittest discover tests`
- [ ] **Step 5: Commit das alterações**
