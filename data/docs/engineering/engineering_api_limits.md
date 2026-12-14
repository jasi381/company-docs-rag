# Public API Limits

## Rate Limits
| Plan | Requests per minute | Daily quota |
| --- | --- | --- |
| Free | 60 | 5,000 |
| Team | 600 | 100,000 |
| Enterprise | 3,000 | Unlimited |

## Exceeding a Limit
The API returns HTTP 429 with a Retry-After header. Clients should use exponential backoff.

## API Versions
Each API version is supported for 24 months after its successor is released.
