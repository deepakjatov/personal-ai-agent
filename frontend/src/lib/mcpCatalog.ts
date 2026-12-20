export type McpCategory = 'google' | 'apps'

export interface McpPreset {
  id: string
  name: string
  short: string
  category: McpCategory
  url: string
  tokenHint: string
  note: string
}

export const MCP_PRESETS: McpPreset[] = [
  {
    id: 'drive',
    name: 'Google Drive MCP',
    short: 'Search, read, create & manage Drive files',
    category: 'google',
    url: 'https://drivemcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable drive.googleapis.com and drivemcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'docs',
    name: 'Google Docs MCP',
    short: 'Read and edit Google Docs documents',
    category: 'google',
    url: 'https://docsmcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable docs.googleapis.com and docsmcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'sheets',
    name: 'Google Sheets MCP',
    short: 'Inspect and update spreadsheets',
    category: 'google',
    url: 'https://sheetsmcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable sheets.googleapis.com and sheetsmcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'gmail',
    name: 'Gmail MCP',
    short: 'Search and manage Gmail via MCP tools',
    category: 'google',
    url: 'https://gmailmcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable gmail.googleapis.com and gmailmcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'calendar',
    name: 'Google Calendar MCP',
    short: 'Check schedules and manage calendar events',
    category: 'google',
    url: 'https://calendarmcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable calendar-json.googleapis.com and calendarmcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'slides',
    name: 'Google Slides MCP',
    short: 'Read and update slide presentations',
    category: 'google',
    url: 'https://slidesmcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable slides.googleapis.com and slidesmcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'tasks',
    name: 'Google Tasks MCP',
    short: 'View and organize task lists',
    category: 'google',
    url: 'https://tasksmcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable tasks.googleapis.com and tasksmcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'chat',
    name: 'Google Chat MCP',
    short: 'Search spaces and read Chat messages',
    category: 'google',
    url: 'https://chatmcp.googleapis.com/mcp/v1',
    tokenHint: 'OAuth token from an AI-agent Google client',
    note: 'Enable chat.googleapis.com and chatmcp.googleapis.com in Google Cloud with an AI-agent OAuth client.',
  },
  {
    id: 'github',
    name: 'GitHub MCP',
    short: 'Repositories, issues, PRs & code search',
    category: 'apps',
    url: 'https://api.githubcopilot.com/mcp/',
    tokenHint: 'GitHub PAT or OAuth bearer token',
    note: 'Use a fine-grained GitHub Personal Access Token (or OAuth token) with only the repo permissions you need.',
  },
  {
    id: 'notion',
    name: 'Notion MCP',
    short: 'Search, read & update Notion pages and DBs',
    category: 'apps',
    url: 'https://mcp.notion.com/mcp',
    tokenHint: 'Notion MCP OAuth bearer token',
    note: 'Notion’s hosted MCP server expects an OAuth bearer token authorized for your Notion workspace.',
  },
  {
    id: 'slack',
    name: 'Slack MCP',
    short: 'Search channels, threads & workspace messages',
    category: 'apps',
    url: 'https://mcp.slack.com/mcp',
    tokenHint: 'Slack OAuth bearer token',
    note: 'Use a Slack OAuth user/bot token granted the Slack MCP scopes for your workspace.',
  },
  {
    id: 'linear',
    name: 'Linear MCP',
    short: 'Issues, projects & cycles (read-only default)',
    category: 'apps',
    url: 'https://mcp.linear.app/mcp/readonly',
    tokenHint: 'Linear OAuth token or API key',
    note: 'Pre-filled with Linear’s read-only endpoint. Change to https://mcp.linear.app/mcp only if you want write tools.',
  },
  {
    id: 'figma',
    name: 'Figma MCP',
    short: 'Inspect design files, components & frames',
    category: 'apps',
    url: 'https://mcp.figma.com/mcp',
    tokenHint: 'Figma OAuth bearer token',
    note: 'Provide a Figma OAuth bearer token authorized to access the target design files.',
  },
  {
    id: 'atlassian',
    name: 'Atlassian MCP',
    short: 'Jira issues & Confluence pages',
    category: 'apps',
    url: 'https://mcp.atlassian.com/v1/mcp',
    tokenHint: 'Atlassian OAuth bearer token',
    note: 'Connect Jira and Confluence with an Atlassian OAuth token. Use /v2/mcp if your gateway requires v2.',
  },
]
