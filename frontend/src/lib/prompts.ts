import { CodeXml, Lightbulb, FileText, ListChecks, Braces, GraduationCap, type LucideIcon } from 'lucide-react'

export const prompts: { title: string; icon: LucideIcon; color: string; text: string }[] = [
  { title: 'Write code', icon: CodeXml, color: 'peach', text: 'Write well-structured code with a small usage example for ' },
  { title: 'Brainstorm', icon: Lightbulb, color: 'lilac', text: 'Brainstorm five different approaches to ' },
  { title: 'Summarize', icon: FileText, color: 'sky', text: 'Summarize the main ideas and key takeaways of the following text:\n\n' },
  { title: 'Make a plan', icon: ListChecks, color: 'mint', text: 'Create a step-by-step plan with milestones for ' },
  { title: 'Debug a problem', icon: Braces, color: 'peach', text: 'Help me find the cause of this error. Explain a minimal fix and how to test it:\n\n' },
  { title: 'Learn a topic', icon: GraduationCap, color: 'sky', text: 'Explain the following topic from first principles and include one worked example:\n\n' },
]
