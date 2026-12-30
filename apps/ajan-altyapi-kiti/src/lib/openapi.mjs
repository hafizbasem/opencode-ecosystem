// B4: OpenAPI 3.1 dokumani - server.mjs route'lariyla birebir uyumlu.
// buildOpenAPI(config, version) -> dokuman nesnesi. Token degerleri dokumanda YOKTUR;
// yalnizca bearerAuth semasi tarif edilir (GET /openapi.json da token korumalidir;
// /health ve opsiyonel statik /panel kabugu disinda tum endpointler token ister).

const ref = (name) => ({ $ref: `#/components/schemas/${name}` });

function jsonContent(schema) {
  return { 'application/json': { schema } };
}

function jsonResponse(description, schema) {
  return { description, content: jsonContent(schema) };
}

function errorResponses(extra = {}) {
  return {
    '400': jsonResponse('Gecersiz istek', ref('Error')),
    '401': jsonResponse('Gecersiz veya eksik Bearer token', ref('Error')),
    '403': jsonResponse('Yazma icin admin token gerekir / erisim reddedildi', ref('Error')),
    '404': jsonResponse('Kaynak bulunamadi', ref('Error')),
    '405': jsonResponse('Desteklenmeyen HTTP yontemi', ref('Error')),
    '429': jsonResponse('Cok fazla istek (rate limit)', ref('Error')),
    '500': jsonResponse('Sunucu hatasi', ref('Error')),
    ...extra
  };
}

function idParam(description = 'Kaynak kimligi') {
  return { name: 'id', in: 'path', required: true, description, schema: { type: 'string' } };
}

function jobPathParams() { return [idParam('Job kimligi')]; }

export function buildOpenAPI(config = {}, version = '0.0.0') {
  const port = (config && config.controlPlane && config.controlPlane.port) || 28900;
  const profile = (config && config.profile) || null;

  const paths = {
    '/health': {
      get: {
        summary: 'Saglik (public, token gerekmez)',
        operationId: 'getHealth',
        security: [],
        responses: {
          '200': jsonResponse('Servis saglikli', ref('Health')),
          '500': jsonResponse('Sunucu hatasi', ref('Error'))
        }
      }
    },
    '/panel': {
      get: {
        summary: 'Tek dosyalik statik telefon paneli kabugu (yapilandirildiysa; sir icermez, API cagrilari Bearer token ister)',
        operationId: 'getPanel',
        security: [],
        responses: {
          '200': {
            description: 'HTML panel kabugu',
            content: { 'text/html': { schema: { type: 'string' } } }
          },
          '404': jsonResponse('Panel dosyasi yapilandirilmamis', ref('Error'))
        }
      }
    },
    '/mcp': {
      post: {
        summary: 'MCP 2025-11-25 Streamable HTTP JSON-RPC 2.0 ucu (tek mesaj veya batch; Origin + MCP-Protocol-Version denetimli)',
        operationId: 'postMcp',
        parameters: [
          { name: 'MCP-Protocol-Version', in: 'header', schema: { type: 'string', enum: ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05'] } },
          { name: 'X-Session-Id', in: 'header', schema: { type: 'string' } }
        ],
        requestBody: { required: true, content: jsonContent({ description: 'JSON-RPC 2.0 istek nesnesi veya dizisi' }) },
        responses: {
          '200': jsonResponse('JSON-RPC 2.0 yaniti', { description: 'JSON-RPC 2.0 yanit nesnesi veya dizisi' }),
          '202': { description: 'Yalniz bildirim (notification) kabul edildi' },
          ...errorResponses()
        }
      },
      delete: {
        summary: 'MCP Streamable HTTP oturum sonlandirma (stateless 204)',
        operationId: 'deleteMcp',
        responses: {
          '204': { description: 'Oturum kapatildi' },
          ...errorResponses()
        }
      }
    },
    '/openapi.json': {
      get: {
        summary: 'Bu OpenAPI dokumani (token korumali)',
        operationId: 'getOpenAPI',
        responses: {
          '200': jsonResponse('OpenAPI 3.1 dokumani', { type: 'object', description: 'OpenAPI 3.1 dokumani' }),
          ...errorResponses()
        }
      }
    },
    '/metrics': {
      get: {
        summary: 'Prometheus metrikleri (read token yeter)',
        operationId: 'getMetrics',
        responses: {
          '200': {
            description: 'Prometheus text exposition format',
            content: { 'text/plain': { schema: { type: 'string' } } }
          },
          ...errorResponses()
        }
      }
    },
    '/v1/status': {
      get: {
        summary: 'Profil, problar, cache, job ozeti, devre kesici ve fallback durumu',
        operationId: 'getStatus',
        responses: {
          '200': jsonResponse('Durum', ref('Status')),
          ...errorResponses()
        }
      }
    },
    '/v1/fleet': {
      get: {
        summary: 'Cok makineli filodaki diger PC\'lerin (work <-> personal) paralel saglik durumu',
        operationId: 'getFleet',
        responses: {
          '200': jsonResponse('Filo durumu', ref('FleetResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/jobs': {
      get: {
        summary: 'Job listesi',
        operationId: 'listJobs',
        parameters: [{ name: 'limit', in: 'query', schema: { type: 'integer', default: 30 } }],
        responses: {
          '200': jsonResponse('Job listesi', { type: 'object', required: ['jobs'], properties: { jobs: { type: 'array', items: ref('Job') } } }),
          ...errorResponses()
        }
      },
      post: {
        summary: 'Job olustur (kuyruga ekle)',
        operationId: 'createJob',
        parameters: [
          { name: 'Idempotency-Key', in: 'header', schema: { type: 'string' } },
          { name: 'X-Session-Id', in: 'header', schema: { type: 'string' } }
        ],
        requestBody: { required: true, content: jsonContent(ref('JobCreateRequest')) },
        responses: {
          '202': jsonResponse('Job kabul edildi', ref('JobCreateResponse')),
          '200': jsonResponse('Ayni Idempotency-Key ile job zaten var (duplicate)', ref('JobCreateResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/jobs/{id}': {
      get: {
        summary: 'Job detayi',
        operationId: 'getJob',
        parameters: jobPathParams(),
        responses: {
          '200': jsonResponse('Job', { type: 'object', required: ['job'], properties: { job: ref('Job') } }),
          ...errorResponses()
        }
      },
      delete: {
        summary: 'Job iptali (queued -> cancelled; running -> cancelRequested + AbortSignal)',
        operationId: 'cancelJob',
        parameters: jobPathParams(),
        responses: {
          '200': jsonResponse('Job', { type: 'object', required: ['job'], properties: { job: ref('Job') } }),
          ...errorResponses()
        }
      }
    },
    '/v1/jobs/{id}/events': {
      get: {
        summary: 'Job durum akisi (SSE push, en fazla 25 sn)',
        operationId: 'getJobEvents',
        parameters: jobPathParams(),
        responses: {
          '200': {
            description: 'text/event-stream; her olay data: {"job": {...}}',
            content: { 'text/event-stream': { schema: { type: 'string' } } }
          },
          '503': jsonResponse('Cok fazla eszamanli SSE baglantisi (sse_busy)', ref('Error')),
          ...errorResponses()
        }
      }
    },
    '/v1/desktop-lock': {
      get: {
        summary: 'Masaustu kilidi durumu',
        operationId: 'getDesktopLock',
        responses: {
          '200': jsonResponse('Kilit durumu', ref('DesktopLockResponse')),
          ...errorResponses()
        }
      },
      post: {
        summary: 'Masaustu kilidini al (heartbeat icin ayni sahip tekrar POST edebilir)',
        operationId: 'acquireDesktopLock',
        requestBody: { required: true, content: jsonContent(ref('DesktopLockAcquireRequest')) },
        responses: {
          '200': jsonResponse('Kilit durumu', ref('DesktopLockResponse')),
          '409': jsonResponse('Kilit baska sahipte', ref('DesktopLockConflict')),
          ...errorResponses()
        }
      },
      delete: {
        summary: 'Masaustu kilidini birak',
        operationId: 'releaseDesktopLock',
        requestBody: { required: true, content: jsonContent(ref('DesktopLockReleaseRequest')) },
        responses: {
          '200': jsonResponse('Kilit durumu', ref('DesktopLockResponse')),
          '409': jsonResponse('Kilit baska sahipte', ref('DesktopLockConflict')),
          ...errorResponses()
        }
      }
    },
    '/v1/artifacts': {
      get: {
        summary: 'Artifact listesi',
        operationId: 'listArtifacts',
        parameters: [
          { name: 'tag', in: 'query', schema: { type: 'string' } },
          { name: 'kind', in: 'query', schema: { type: 'string' } },
          { name: 'limit', in: 'query', schema: { type: 'integer' } }
        ],
        responses: {
          '200': jsonResponse('Artifact listesi', { type: 'object', required: ['artifacts'], properties: { artifacts: { type: 'array', items: ref('ArtifactMeta') } } }),
          ...errorResponses()
        }
      },
      post: {
        summary: 'Artifact kaydet: ya title+content ya da allowlist koklerinden {path}',
        operationId: 'createArtifact',
        description: 'path mutlak olmali, izinli kok altinda (artifacts/reportDir/skills) ve hassas olmayan (secrets/.env/audit haric, <=1 MB) bir dosya olmalidir; aksi 403/413.',
        requestBody: { required: true, content: jsonContent(ref('ArtifactCreateRequest')) },
        responses: {
          '201': jsonResponse('Kaydedilen artifact meta bilgisi', { type: 'object', required: ['artifact'], properties: { artifact: ref('ArtifactMeta') } }),
          '413': jsonResponse('Dosya veya istek govdesi cok buyuk', ref('Error')),
          ...errorResponses()
        }
      }
    },
    '/v1/artifacts/{id}': {
      get: {
        summary: 'Artifact detayi (icerik dahil)',
        operationId: 'getArtifact',
        parameters: [idParam('Artifact kimligi')],
        responses: {
          '200': jsonResponse('Artifact', { type: 'object', required: ['artifact'], properties: { artifact: ref('Artifact') } }),
          ...errorResponses()
        }
      },
      delete: {
        summary: 'Artifact sil (admin token gerekir; bilgi indeksi ve arama onbellegi guncellenir)',
        operationId: 'deleteArtifact',
        parameters: [idParam('Artifact kimligi')],
        responses: {
          '200': jsonResponse('Silme sonucu', ref('ArtifactDeleteResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/ask': {
      post: {
        summary: 'Yedek zekaya (OpenRouter) soru; ayni anda en fazla 2, ucuncusu 503 ask_busy',
        operationId: 'ask',
        requestBody: { required: true, content: jsonContent(ref('AskRequest')) },
        responses: {
          '200': jsonResponse('Yanit', ref('AskResponse')),
          '502': jsonResponse('OpenRouter hatasi', ref('Error')),
          '503': jsonResponse('Yedek hazir degil (fallback_unavailable) veya ask_busy (Retry-After)', ref('Error')),
          ...errorResponses()
        }
      }
    },
    '/v1/skills': {
      get: {
        summary: 'OpenCode skill listesi',
        operationId: 'listSkills',
        responses: {
          '200': jsonResponse('Skill listesi', { type: 'object', required: ['skills'], properties: { skills: { type: 'array', items: ref('Skill') } } }),
          ...errorResponses()
        }
      }
    },
    '/v1/search': {
      get: {
        summary: 'Artifact bilgi indeksinde BM25 ile ara',
        operationId: 'search',
        parameters: [
          { name: 'q', in: 'query', required: true, schema: { type: 'string' } },
          { name: 'limit', in: 'query', schema: { type: 'integer', default: 5, maximum: 20 } }
        ],
        responses: {
          '200': jsonResponse('Arama sonuclari', ref('SearchResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/notify': {
      post: {
        summary: 'Webhook bildirimi gonder',
        operationId: 'notify',
        requestBody: { required: true, content: jsonContent(ref('NotifyRequest')) },
        responses: {
          '200': jsonResponse('Teslim ozeti', ref('NotifyResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/hooks/{name}': {
      post: {
        summary: 'Tanimli hook prompt sablonunu parametrelerle doldurup job olustur',
        operationId: 'triggerHook',
        parameters: [
          { name: 'name', in: 'path', required: true, schema: { type: 'string' }, description: 'controlPlane.hooks anahtari' },
          { name: 'Idempotency-Key', in: 'header', schema: { type: 'string' } }
        ],
        requestBody: { required: false, content: jsonContent({ type: 'object', additionalProperties: true, description: 'Sablon degiskenleri ({{key}})' }) },
        responses: {
          '202': jsonResponse('Job olusturuldu', ref('JobCreateResponse')),
          '200': jsonResponse('Ayni Idempotency-Key ile mevcut job dondu (duplicate)', ref('JobCreateResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/schedules': {
      get: {
        summary: 'Gunluk zamanlamalar ve son calisma tarihi',
        operationId: 'listSchedules',
        responses: {
          '200': jsonResponse('Zamanlamalar', { type: 'object', required: ['schedules'], properties: { schedules: { type: 'array', items: ref('Schedule') } } }),
          ...errorResponses()
        }
      }
    },
    '/v1/cache': {
      get: {
        summary: 'Cache istatistikleri ve bilgi indeksi ozeti',
        operationId: 'getCache',
        responses: {
          '200': jsonResponse('Cache durumu', ref('CacheResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/audit': {
      get: {
        summary: 'Hash-chain audit kayitlari ve tam zincir dogrulama sonucu (yalniz admin token)',
        operationId: 'listAudit',
        parameters: [
          { name: 'tail', in: 'query', schema: { type: 'integer', default: 50, minimum: 0, maximum: 500 } }
        ],
        responses: {
          '200': jsonResponse('Audit kayitlari ve zincir durumu', ref('AuditResponse')),
          '503': jsonResponse('Audit tanimli degil', ref('Error')),
          ...errorResponses()
        }
      }
    },
    '/v1/guardian': {
      get: {
        summary: 'ajan-guardian.mjs guvenlik olaylari (engellenen sir/komut/dongu/kilit + redaksiyon telemetrisi, read token yeter)',
        operationId: 'listGuardianEvents',
        parameters: [
          { name: 'tail', in: 'query', schema: { type: 'integer', default: 50, minimum: 0, maximum: 500 } }
        ],
        responses: {
          '200': jsonResponse('Guardian olaylari ve sayaclari', ref('GuardianResponse')),
          ...errorResponses()
        }
      }
    },
    '/v1/admin/kill': {
      post: {
        summary: 'Kill switch: scope=queue yalniz kuyruktakileri, scope=all calisan+yedekteki isleri de iptal eder (L7/V4)',
        operationId: 'adminKill',
        requestBody: { required: false, content: jsonContent(ref('KillRequest')) },
        responses: {
          '200': jsonResponse('Kill switch ozeti', ref('KillResponse')),
          ...errorResponses()
        }
      }
    }
  };

  return {
    openapi: '3.1.0',
    info: {
      title: 'Ajan Kontrol Duzlemi',
      version: String(version || '0.0.0'),
      description: 'Yerel kontrol duzlemi: is kuyrugu, artifact deposu, BM25 bilgi aramasi, yedek zeka, hash-chain audit ve bildirimler. Bearer token zorunlu (/health ve opsiyonel /panel kabugu haric). Yazma islemleri ve /v1/audit admin token ister; diger GET uclari read token ile calisir.'
        + (profile ? ` Profil: ${profile}.` : '')
    },
    servers: [{ url: `http://127.0.0.1:${port}` }],
    security: [{ bearerAuth: [] }],
    paths,
    components: {
      securitySchemes: {
        bearerAuth: { type: 'http', scheme: 'bearer', bearerFormat: 'opaque', description: 'Authorization: Bearer <token>' }
      },
      schemas: {
        Error: {
          type: 'object',
          required: ['error'],
          properties: {
            error: {
              type: 'object',
              required: ['code', 'message'],
              properties: {
                code: { type: 'string', examples: ['unauthorized', 'forbidden', 'not_found', 'validation_error', 'ask_busy', 'method_not_allowed'] },
                message: { type: 'string' }
              }
            }
          }
        },
        Health: {
          type: 'object',
          required: ['ok', 'service', 'version'],
          properties: {
            ok: { type: 'boolean' },
            service: { type: 'string', example: 'ajan-agentd' },
            version: { type: 'string' },
            profile: { type: ['string', 'null'] },
            label: { type: ['string', 'null'] },
            uptimeSec: { type: 'integer' },
            time: { type: 'string', format: 'date-time' }
          }
        },
        Status: {
          type: 'object',
          required: ['ok', 'probes', 'cache', 'jobs', 'artifacts'],
          properties: {
            ok: { type: 'boolean' },
            version: { type: 'string' },
            profile: { type: ['string', 'null'] },
            label: { type: ['string', 'null'] },
            machine: { type: 'object', additionalProperties: true },
            stateBackend: { type: ['string', 'null'], enum: ['sqlite', 'json', null] },
            probes: { type: 'object', additionalProperties: true },
            guardian: { type: 'object', additionalProperties: true },
            cache: ref('CacheStats'),
            jobs: ref('JobCounts'),
            artifacts: { type: 'integer', description: 'Artifact sayisi' },
            schedules: { type: 'object', additionalProperties: true },
            webhooks: { type: 'array', items: { type: 'object', additionalProperties: true } },
            fallback: { type: ['object', 'null'], additionalProperties: true },
            auth: {
              type: 'object',
              properties: {
                scopes: { type: 'array', items: { type: 'string', enum: ['admin', 'read'] } },
                scope: { type: ['string', 'null'] },
                readTokenExpiresAt: { type: ['string', 'null'], format: 'date-time' },
                readTokenExpired: { type: 'boolean' },
                readTokenTtlHours: { type: ['number', 'null'] }
              }
            }
          }
        },
        CacheStats: {
          type: 'object',
          properties: {
            size: { type: 'integer' },
            hits: { type: 'integer' },
            misses: { type: 'integer' },
            coalesced: { type: 'integer' },
            ttlMs: { type: 'integer' }
          }
        },
        CircuitStatus: {
          type: 'object',
          properties: {
            open: { type: 'boolean' },
            consecutiveProviderErrors: { type: 'integer' },
            until: { type: ['string', 'null'], format: 'date-time' },
            lastErrorCode: { type: ['string', 'null'] }
          }
        },
        JobCounts: {
          type: 'object',
          properties: {
            total: { type: 'integer' },
            queued: { type: 'integer' },
            running: { type: 'integer' },
            completed: { type: 'integer' },
            failed: { type: 'integer' },
            blocked: { type: 'integer' },
            cancelled: { type: 'integer' },
            fallback: { type: 'integer' },
            fallbackRate: { type: 'number' },
            circuit: { oneOf: [ref('CircuitStatus'), { type: 'null' }] }
          }
        },
        Job: {
          type: 'object',
          required: ['id', 'prompt', 'status'],
          properties: {
            id: { type: 'string' },
            prompt: { type: 'string' },
            agent: { type: 'string' },
            title: { type: ['string', 'null'] },
            timeoutMs: { type: ['integer', 'null'] },
            source: { type: 'string' },
            kind: { type: 'string', enum: ['text', 'action'], default: 'text' },
            status: { type: 'string', enum: ['queued', 'running', 'completed', 'failed', 'blocked', 'cancelled'] },
            attempts: { type: 'integer' },
            maxAttempts: { type: 'integer' },
            createdAt: { type: 'string', format: 'date-time' },
            updatedAt: { type: 'string', format: 'date-time' },
            startedAt: { type: ['string', 'null'], format: 'date-time' },
            finishedAt: { type: ['string', 'null'], format: 'date-time' },
            durationMs: { type: ['integer', 'null'] },
            result: { type: ['string', 'null'] },
            error: { type: ['string', 'null'] },
            errorCode: { type: ['string', 'null'] },
            artifactId: { type: ['string', 'null'] },
            fallback: { type: ['string', 'null'] },
            fallbackActive: { type: 'boolean' },
            model: { type: ['string', 'null'] },
            sessionId: { type: ['string', 'null'] },
            usage: { type: ['object', 'null'], additionalProperties: true },
            toolCount: { type: ['integer', 'null'] },
            primaryError: { type: ['string', 'null'] },
            cancelRequested: { type: 'boolean' }
          }
        },
        JobCreateRequest: {
          type: 'object',
          required: ['prompt'],
          properties: {
            prompt: { type: 'string', minLength: 1 },
            agent: { type: 'string', pattern: '^[a-z0-9][a-z0-9_-]{0,63}$' },
            title: { type: 'string' },
            timeoutMs: { type: 'integer', minimum: 1000, maximum: 3600000 },
            source: { type: 'string', default: 'api' },
            kind: { type: 'string', enum: ['text', 'action'], default: 'text', description: 'action isleri yedekle tamamlanamaz, blocked olur (ADR-04)' }
          }
        },
        JobCreateResponse: {
          type: 'object',
          required: ['job', 'duplicate'],
          properties: {
            job: ref('Job'),
            duplicate: { type: 'boolean' }
          }
        },
        ArtifactMeta: {
          type: 'object',
          required: ['id', 'title', 'kind', 'file'],
          properties: {
            id: { type: 'string' },
            title: { type: 'string' },
            kind: { type: 'string' },
            tags: { type: 'array', items: { type: 'string' } },
            actor: { type: 'string' },
            source: {},
            file: { type: 'string' },
            bytes: { type: 'integer' },
            sha256: { type: 'string' },
            createdAt: { type: 'string', format: 'date-time' }
          }
        },
        Artifact: {
          allOf: [ref('ArtifactMeta'), { type: 'object', required: ['content'], properties: { content: { type: 'string' } } }]
        },
        ArtifactDeleteResponse: {
          type: 'object',
          required: ['ok', 'deleted'],
          properties: {
            ok: { type: 'boolean' },
            deleted: { type: 'string' },
            artifact: { type: 'object', properties: { id: { type: 'string' }, title: { type: ['string', 'null'] } } }
          }
        },
        ArtifactCreateRequest: {
          type: 'object',
          description: 'Iki bicimden biri: (1) title+content dogrudan, (2) allowlist kokleri altindaki mutlak path (hassas yollar reddedilir, <=1 MB).',
          anyOf: [
            { required: ['title', 'content'] },
            { required: ['path'] }
          ],
          properties: {
            title: { type: 'string', description: 'path biciminde verilmezse dosya adindan alinir' },
            content: { type: 'string' },
            path: { type: 'string', description: 'Mutlak yol; artifacts, paths.reportDir veya ~/.config/opencode/skills altinda olmali (aksi 403)' },
            tags: { type: 'array', items: { type: 'string' }, default: [] },
            kind: { type: 'string', default: 'note' },
            actor: { type: 'string', default: 'api' },
            source: {}
          }
        },
        AskRequest: {
          type: 'object',
          required: ['prompt'],
          properties: {
            prompt: { type: 'string', minLength: 1 },
            system: { type: 'string' },
            maxTokens: { type: 'integer', minimum: 16, maximum: 32000 }
          }
        },
        AskResponse: {
          type: 'object',
          required: ['ok', 'text'],
          properties: {
            ok: { type: 'boolean' },
            text: { type: 'string' },
            model: { type: ['string', 'null'] },
            usage: { type: ['object', 'null'], additionalProperties: true },
            finishReason: { type: ['string', 'null'] }
          }
        },
        Skill: {
          type: 'object',
          required: ['id', 'name'],
          properties: {
            id: { type: 'string' },
            name: { type: 'string' },
            description: { type: 'string' },
            file: { type: 'string' }
          }
        },
        SearchResponse: {
          type: 'object',
          required: ['query', 'results'],
          properties: {
            query: { type: 'string' },
            results: { type: 'array', items: { type: 'object', additionalProperties: true } },
            index: { type: 'object', properties: { docs: { type: 'integer' }, terms: { type: 'integer' }, builtAt: {} } }
          }
        },
        NotifyRequest: {
          type: 'object',
          required: ['message'],
          properties: {
            message: { type: 'string' },
            title: { type: 'string', default: 'Ajan bildirimi' },
            event: { type: 'string', default: 'notify' }
          }
        },
        NotifyResponse: {
          type: 'object',
          required: ['delivered', 'results'],
          properties: {
            delivered: { type: 'integer' },
            results: { type: 'array', items: { type: 'object', additionalProperties: true } }
          }
        },
        DesktopLockAcquireRequest: {
          type: 'object',
          required: ['owner'],
          properties: {
            owner: { type: 'string', minLength: 1 },
            ttlSec: { type: 'integer', minimum: 1 }
          }
        },
        DesktopLockReleaseRequest: {
          type: 'object',
          required: ['owner'],
          properties: { owner: { type: 'string', minLength: 1 } }
        },
        DesktopLock: {
          type: 'object',
          properties: {
            locked: { type: 'boolean' },
            owner: { type: ['string', 'null'] },
            expiresAt: { type: ['string', 'null'] }
          },
          additionalProperties: true
        },
        DesktopLockResponse: {
          type: 'object',
          required: ['lock'],
          properties: { lock: ref('DesktopLock'), released: { type: 'boolean' } }
        },
        DesktopLockConflict: {
          type: 'object',
          required: ['error'],
          properties: {
            error: {
              type: 'object',
              required: ['code', 'message'],
              properties: {
                code: { type: 'string', example: 'desktop_locked' },
                message: { type: 'string' }
              }
            },
            lock: ref('DesktopLock')
          }
        },
        Schedule: {
          type: 'object',
          required: ['id', 'at'],
          properties: {
            id: { type: 'string' },
            at: { type: 'string' },
            days: { type: ['array', 'null'], items: { type: 'integer' } },
            agent: { type: ['string', 'null'] },
            tz: { type: ['string', 'null'] },
            enabled: { type: 'boolean' },
            lastRunDate: { type: ['string', 'null'] }
          }
        },
        CacheResponse: {
          type: 'object',
          required: ['cache'],
          properties: {
            cache: ref('CacheStats'),
            knowledge: { type: 'object', properties: { docs: { type: 'integer' }, terms: { type: 'integer' }, builtAt: {} } }
          }
        },
        AuditRecord: {
          type: 'object',
          required: ['ts', 'seq', 'prevHash', 'hash', 'event', 'actor'],
          properties: {
            ts: { type: 'string', format: 'date-time' },
            seq: { type: 'integer' },
            prevHash: { type: 'string' },
            hash: { type: 'string' },
            event: { type: 'string' },
            actor: { type: 'string' },
            detail: {}
          }
        },
        AuditChain: {
          type: 'object',
          required: ['ok', 'valid', 'count'],
          properties: {
            ok: { type: 'boolean' },
            valid: { type: 'boolean' },
            count: { type: 'integer' },
            brokenAt: { type: ['object', 'null'], additionalProperties: true }
          }
        },
        AuditResponse: {
          type: 'object',
          required: ['ok', 'records', 'total', 'chain', 'verified'],
          properties: {
            ok: { type: 'boolean' },
            records: { type: 'array', items: ref('AuditRecord') },
            entries: { type: 'array', items: ref('AuditRecord') },
            total: { type: 'integer' },
            tail: { type: 'integer' },
            chain: ref('AuditChain'),
            verified: { type: 'boolean' },
            valid: { type: 'boolean' }
          }
        },
        KillRequest: {
          type: 'object',
          properties: { scope: { type: 'string', enum: ['all', 'queue'], default: 'all' } }
        },
        KillResponse: {
          type: 'object',
          required: ['ok', 'scope', 'cancelled', 'stopRequested'],
          properties: {
            ok: { type: 'boolean' },
            scope: { type: 'string', enum: ['all', 'queue'] },
            cancelled: { type: 'integer' },
            stopRequested: { type: 'integer' }
          }
        },
        FleetResponse: {
          type: 'object',
          required: ['ok', 'self', 'total', 'online', 'offline', 'peers'],
          properties: {
            ok: { type: 'boolean' },
            self: { type: 'object', additionalProperties: true },
            total: { type: 'integer' },
            online: { type: 'integer' },
            offline: { type: 'integer' },
            peers: { type: 'array', items: { type: 'object', additionalProperties: true } },
            checkedAt: { type: 'string', format: 'date-time' }
          }
        },
        GuardianEvent: {
          type: 'object',
          properties: {
            ts: { type: 'string', format: 'date-time' },
            profile: { type: 'string' },
            machine: { type: 'string' },
            event: { type: 'string' },
            tool: { type: 'string' },
            sessionId: { type: 'string' },
            detail: { type: 'string' }
          }
        },
        GuardianResponse: {
          type: 'object',
          required: ['ok', 'exists', 'total', 'counts', 'events'],
          properties: {
            ok: { type: 'boolean' },
            exists: { type: 'boolean' },
            total: { type: 'integer' },
            tail: { type: 'integer' },
            counts: { type: 'object', additionalProperties: { type: 'integer' } },
            events: { type: 'array', items: ref('GuardianEvent') }
          }
        }
      }
    }
  };
}
