import { z } from 'zod';

const logLevels = ['fatal', 'error', 'warn', 'info', 'debug', 'trace', 'silent'] as const;
const repositoryModes = ['graphql', 'mock'] as const;

const envSchema = z.object({
  PORT: z.coerce.number().int().min(1).max(65535).default(3001),
  HOST: z.string().trim().min(1).default('0.0.0.0'),
  LOG_LEVEL: z.enum(logLevels).default('info'),
  REPOSITORY_MODE: z.enum(repositoryModes).default('graphql'),
  REPOSITORY_URL: z
    .string()
    .trim()
    .url()
    .default('http://repository:8000')
    .transform((value) => value.replace(/\/+$/, '')),
  REPOSITORY_TIMEOUT_MS: z.coerce.number().int().min(100).max(60000).default(5000),
});

export type AppConfig = z.infer<typeof envSchema>;
export type RepositoryMode = AppConfig['REPOSITORY_MODE'];

export function loadConfig(env: NodeJS.ProcessEnv = process.env): AppConfig {
  const result = envSchema.safeParse(env);
  if (!result.success) {
    const details = result.error.issues
      .map((issue) => `${issue.path.join('.') || 'env'}: ${issue.message}`)
      .join('; ');
    throw new Error(`Invalid environment configuration: ${details}`);
  }
  return result.data;
}
