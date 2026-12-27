# Plano de Implementação: Resiliência de Energia e Organização de Dispositivos (EDP Solar)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implementar persistência dos sensores de energia acumulada após reinício do Home Assistant (`RestoreEntity`), migrar as chamadas REST para `aiohttp` assíncrono nativo, segregar os dispositivos no Device Registry do Home Assistant por medidor com números de série reais e adicionar configuração interativa de timeouts via `OptionsFlow`.

**Architecture:**
- Estender sensores de energia acumulada com `RestoreEntity` no `sensor.py`, inicializando o acumulador a partir do estado anterior no arranque (`async_added_to_hass`).
- Substituir a utilização síncrona de `requests` em `edp_solar_api.py` pela sessão `aiohttp` nativa do Home Assistant (`async_get_clientsession`), removendo chamadas desnecessárias no executor.
- Atualizar a propriedade `device_info` dos sensores em `sensor.py` e `binary_sensor.py`, associando cada entidade ao seu equipamento respetivo: Hub da Instalação (`EDP Solar`), Medidor de Produção (`EDP Solar Production Meter`) e Medidor de Rede (`EDP Solar Grid Meter`), com os números de série e modelos correspondentes.
- Criar `OptionsFlowHandler` em `config_flow.py` para permitir configurar o `stale_timeout` (tolerância de inatividade de 15s a 120s) e intervalo de ativação MQTT via interface web do Home Assistant.

**Tech Stack:** Python 3.13, Home Assistant Core APIs (`RestoreEntity`, `SensorEntity`, `BinarySensorEntity`, `OptionsFlow`, `aiohttp_client`), `unittest`.

## Global Constraints
- Manter total compatibilidade retroativa com os `unique_id` existentes dos sensores (`edp_solar_instant_power_*`, `edp_solar_energy_*`).
- Não quebrar o painel de energia do Home Assistant (`device_class: energy`, `state_class: total_increasing`, `native_unit_of_measurement: Wh`).
- Thread safety rigoroso com `self._lock` em `edp_solar_api.py`.
- Suite de testes unitários automatizada com 100% de passagem a cada passo.

---

### Task 1: Persistência de Energia com RestoreEntity

**Files:**
- Modify: `custom_components/edp_solar/sensor.py`
- Modify: `custom_components/edp_solar/edp_solar_api.py`
- Test: `tests/test_energy_restore.py`

**Interfaces:**
- `TrapezoidalRiemannSum.set_initial_sum(initial_sum: float)`
- `EdpSolarEnergyBase(EdpSolarBaseSensor, RestoreEntity)`

- [ ] **Step 1: Escrever teste de restauração de estado de energia**
  Criar `tests/test_energy_restore.py` testando a inicialização do `TrapezoidalRiemannSum` com valor restaurado do Home Assistant (ex: 12500.0 Wh restaurados continuam a somar novos incrementos).
- [ ] **Step 2: Executar teste para verificar falha**
  Executar: `python -m unittest tests/test_energy_restore.py`
- [ ] **Step 3: Implementar `set_initial_sum` em `trapezoidal_riemann_sum.py` e `RestoreEntity` nos 4 sensores de energia em `sensor.py`**
- [ ] **Step 4: Executar os testes e validar aprovação**
  Executar: `python -m unittest discover tests`
- [ ] **Step 5: Commit das alterações**

---

### Task 2: Migração de Chamadas REST para aiohttp

**Files:**
- Modify: `custom_components/edp_solar/edp_solar_api.py`
- Test: `tests/test_edp_solar_api.py`

**Interfaces:**
- `_async_retrieve_devices_and_modules(session: aiohttp.ClientSession)` usando `async with session.get(...)` sem `requests.get`.

- [ ] **Step 1: Escrever teste unitário com mock de aiohttp**
- [ ] **Step 2: Executar teste e validar falha**
- [ ] **Step 3: Refatorar `_async_retrieve_devices_and_modules` para usar `aiohttp` assíncrono nativo**
- [ ] **Step 4: Executar todos os testes**
  Executar: `python -m unittest discover tests`
- [ ] **Step 5: Commit das alterações**

---

### Task 3: Segregação no Device Registry por Medidor

**Files:**
- Modify: `custom_components/edp_solar/sensor.py`
- Modify: `custom_components/edp_solar/binary_sensor.py`
- Test: `tests/test_meter_status_sensors.py`

**Interfaces:**
- Dispositivo Hub: `(DOMAIN, entry_id)` - "EDP Solar Hub" (Consumo da Casa, User ID, House ID)
- Dispositivo Produção: `(DOMAIN, f"{entry_id}_production")` - "EDP Solar Production Meter" via `via_device=(DOMAIN, entry_id)` com serial number real.
- Dispositivo Rede: `(DOMAIN, f"{entry_id}_grid")` - "EDP Solar Grid Meter" via `via_device=(DOMAIN, entry_id)` com serial number real.

- [ ] **Step 1: Atualizar testes para verificar `device_info` de cada medidor**
- [ ] **Step 2: Executar testes para verificar falha**
- [ ] **Step 3: Implementar `device_info` granular em `sensor.py` e `binary_sensor.py`**
- [ ] **Step 4: Executar testes e validar aprovação**
- [ ] **Step 5: Commit das alterações**

---

### Task 4: Suporte a OptionsFlow para Configuração na UI

**Files:**
- Modify: `custom_components/edp_solar/config_flow.py`
- Modify: `custom_components/edp_solar/__init__.py`
- Test: `tests/test_options_flow.py`

**Interfaces:**
- `EdpSolarOptionsFlowHandler(config_entries.OptionsFlow)`
- Opções: `stale_timeout` (default 45s, min 15, max 300).
- `entry.async_on_unload(entry.add_update_listener(update_listener))` para atualizar `api.stale_timeout` em runtime sem reiniciar.

- [ ] **Step 1: Escrever teste para OptionsFlow**
- [ ] **Step 2: Executar teste e verificar falha**
- [ ] **Step 3: Implementar OptionsFlow e update_listener em `config_flow.py` e `__init__.py`**
- [ ] **Step 4: Executar suite completa de testes**
  Executar: `python -m unittest discover tests`
- [ ] **Step 5: Commit das alterações**
