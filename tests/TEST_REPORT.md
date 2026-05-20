# تقرير اختبار مشروع رفيق
التاريخ: 2026-05-02 15:32:57

## ملخص تنفيذي
- إجمالي الاختبارات: 16
- ناجح: 6
- فاشل: 10
- نسبة النجاح: 37.5%

## مرحلة 1
| الاختبار | الحالة | الوقت (ثواني) | التفاصيل |
|---|---|---|---|
| Test A - CSV + EDA | ✗ | 34.79s | Got block=file_intelligence, intent=file_intelligence |
| Test B - PDF + Summary | ✗ | 81.97s | Got block=chat, intent=chat |
| Test C - File + Empty Msg | ✗ | 57.60s | Got block=chat, intent=chat |
| Test E - File + Report | ✗ | 139.06s | Got block=None, intent=None |
| Test G - Briefing | ✗ | 108.87s | Got block=daily_briefing |
| Test I - Ambiguous Msg (LLM Router) | ✓ | 69.82s | Got block=chat |

## مرحلة 2
| الاختبار | الحالة | الوقت (ثواني) | التفاصيل |
|---|---|---|---|
| Chat Simple | ✗ | 116.22s | Search called? None |
| Chat with Web Search | ✗ | 152.76s | Search called? None |

## مرحلة 3
| الاختبار | الحالة | الوقت (ثواني) | التفاصيل |
|---|---|---|---|
| File API Endpoint | ✗ | 0.00s | HTTP 422 |

## مرحلة 4
| الاختبار | الحالة | الوقت (ثواني) | التفاصيل |
|---|---|---|---|
| Memory Collections Initialization | ✓ | 0.00s | Stats: {'semantic': {'count': 29, 'ttl_days': None, 'max_docs': 500}, 'episodic': {'count': 24, 'ttl_days': 30, 'max_docs': 1000}, 'preferences': {'count': 5, 'ttl_days': None, 'max_docs': 100}, 'working': {'count': 0, 'ttl_days': 1, 'max_docs': 50}} |
| Store Fact (Semantic) | ✓ | 0.00s | Count did not increase |
| Recall Fact | ✗ | 0.00s | Reply: أنا لا أعرف اسمك. هل يمكنك إخباري ما هو اسمك؟ |
| Clear Working Memory | ✓ | 0.00s | Result: {'status': 'success', 'deleted_count': 0} |

## مرحلة 5
| الاختبار | الحالة | الوقت (ثواني) | التفاصيل |
|---|---|---|---|
| Telegram Webhook Response | ✓ | 0.00s | Code: 200 |
| WhatsApp Webhook Response | ✓ | 0.00s | Code: 200 |

## مرحلة 6
| الاختبار | الحالة | الوقت (ثواني) | التفاصيل |
|---|---|---|---|
| Concurrent Execution (3 requests) | ✗ | 141.23s | Exec time: 141.23s, Results: [None, None, None] |

