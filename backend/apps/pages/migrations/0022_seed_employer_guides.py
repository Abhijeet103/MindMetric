from django.db import migrations

GUIDES = [{'slug': 'deloitte',
  'company': 'Deloitte',
  'industry': 'Professional services',
  'scope': 'UK early careers programmes',
  'summary': 'Prepare for Deloitte’s UK early-career online assessment, job simulation and interview with numerical '
             'reasoning and workplace practice.',
  'sections': [{'title': 'Immersive online assessment',
                'detail': 'Deloitte describes behavioural scenarios and numerical and verbal reasoning tasks. Some '
                          'responses are timed.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.deloitte.com/uk/en/careers/early-careers/early-careers-assessment.html',
                             'title': 'Deloitte UK early careers assessment'}]},
               {'title': 'Job simulation',
                'detail': 'Depending on your programme, you may respond to workplace scenarios through rankings, '
                          'selections, written responses and video. Some apprenticeship pathways combine stages.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.deloitte.com/uk/en/careers/early-careers/early-careers-assessment.html',
                             'title': 'Deloitte UK early careers assessment'}]}],
  'practice': [{'key': 'shl_verify', 'reason': 'Build numerical and logical reasoning accuracy under time pressure.'},
               {'key': 'verbal_reasoning', 'reason': 'Practise extracting conclusions from written information.'},
               {'key': 'situational_judgement',
                'reason': 'Consider priorities and consequences in workplace scenarios.'},
               {'key': 'work_simulation',
                'reason': 'Practise organizing inbox tasks and applying stated business rules.'}],
  'preparation_steps': ['Review the assessment instructions for your programme and use Deloitte’s candidate zone.',
                        'Practise numerical and verbal questions untimed, then add timing.',
                        'Work through workplace scenarios and explain your choices in your own words.',
                        'Prepare a quiet setting and examples for the interview.'],
  'verified_on': '2026-12-22',
  'is_published': True},
 {'slug': 'pwc',
  'company': 'PwC',
  'industry': 'Professional services',
  'scope': 'UK early careers programmes',
  'summary': 'Prepare for PwC UK’s online behavioural and timed cognitive assessment with reasoning and situational '
             'judgement practice.',
  'sections': [{'title': 'Online assessments',
                'detail': 'PwC UK describes a behavioural assessment and a timed cognitive assessment hosted on SHL. '
                          'The cognitive stage includes numerical, inductive and deductive reasoning.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.pwc.co.uk/careers/early-careers/applying/assessment-selection-process.html',
                             'title': 'PwC UK assessment and selection'}]},
               {'title': 'Later selection stages',
                'detail': 'The careers page describes recorded video interview responses and a virtual assessment '
                          'centre. Further steps depend on the programme.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.pwc.co.uk/careers/early-careers/applying/assessment-selection-process.html',
                             'title': 'PwC UK assessment and selection'}]}],
  'practice': [{'key': 'shl_verify', 'reason': 'Practise the three reasoning skill areas mentioned by PwC.'},
               {'key': 'situational_judgement',
                'reason': 'Use original workplace scenarios to reflect on how different actions affect colleagues and '
                          'customers.'}],
  'preparation_steps': ['Read your programme’s candidate instructions and preparation materials.',
                        'Build fluency with percentages, deductions and visual rules before adding time pressure.',
                        'Reflect on your authentic working preferences and prepare examples of teamwork and learning.'],
  'verified_on': '2026-12-22',
  'is_published': True},
 {'slug': 'p-and-g',
  'company': 'P&G',
  'industry': 'Consumer goods',
  'scope': 'US hiring process; role-dependent assessments',
  'summary': 'Explore P&G’s Peak Performance and interactive assessment stages, with independent practice for '
             'reasoning and workplace skills.',
  'sections': [{'title': 'Peak Performance assessment',
                'detail': 'P&G describes an assessment of background, experience, interests and work-related '
                          'attitudes.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.pgcareers.com/us/en/hiring-process',
                             'title': 'P&G careers hiring process'}]},
               {'title': 'Interactive assessment',
                'detail': 'A role-dependent interactive assessment evaluates cognitive abilities. The exact '
                          'combination of assessments varies with the position.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.pgcareers.com/us/en/hiring-process',
                             'title': 'P&G careers hiring process'}]}],
  'practice': [{'key': 'aptitude',
                'reason': 'Practise general arithmetic, verbal and visual reasoning to build cognitive fluency.'},
               {'key': 'situational_judgement',
                'reason': 'Reflect on workplace priorities and decision-making using original scenarios.'}],
  'preparation_steps': ['Read the official candidate resources and confirm which tests you have been invited to take.',
                        'Practise reasoning tasks at a comfortable pace, then repeat under time pressure.',
                        'Review any mistakes in calculation or logic; respond honestly to work-style and experience '
                        'questions.'],
  'verified_on': '2026-12-22',
  'is_published': True},
 {'slug': 'mckinsey',
  'company': 'McKinsey',
  'industry': 'Consulting',
  'scope': 'Consultant recruitment; role-dependent',
  'summary': 'Understand McKinsey Solve and consultant recruitment, and prepare with independent business reasoning '
             'and case exercises.',
  'sections': [{'title': 'Solve digital assessment',
                'detail': 'McKinsey describes Solve as a game-based assessment designed to demonstrate problem-solving '
                          'ability.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.mckinsey.com/careers/mckinsey-digital-assessment',
                             'title': 'McKinsey Solve assessment guidance'}]},
               {'title': 'How results are used',
                'detail': 'The employer says Solve performance is considered alongside the remainder of the '
                          'application and any additional assessments.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.mckinsey.com/careers/mckinsey-digital-assessment',
                             'title': 'McKinsey Solve assessment guidance'}]}],
  'practice': [{'key': 'consulting',
                'reason': 'Build quantitative and evidence-evaluation skills for unfamiliar problems.'},
               {'key': 'consulting_cases',
                'reason': 'Practise interpreting business exhibits and explaining recommendations; the exercises are '
                          'independent skills drills.'}],
  'preparation_steps': ['Review the official Solve guidance and candidate invitation.',
                        'Practise identifying relevant data, checking constraints and explaining conclusions.',
                        'Work through linked business cases and review arithmetic errors before assessment day.'],
  'verified_on': '2026-12-22',
  'is_published': True},
 {'slug': 'bcg',
  'company': 'BCG',
  'industry': 'Consulting',
  'scope': 'US associate campus recruitment',
  'summary': 'Prepare for the BCG associate recruitment process with independent case reasoning, chart interpretation '
             'and consulting drills.',
  'sections': [{'title': 'Online case',
                'detail': 'BCG describes an online case for selected US associate candidates following the application '
                          'deadline.',
                'evidence': 'employer',
                'sources': [{'url': 'https://careers.bcg.com/global/en/on-campus/united-states-associate-job-opportunities',
                             'title': 'BCG US associate recruiting'}]},
               {'title': 'Consulting Career Assessment',
                'detail': 'BCG describes a separate assessment intended to learn more about candidates beyond their '
                          'application materials. Check the invitation for the sequence that applies.',
                'evidence': 'employer',
                'sources': [{'url': 'https://careers.bcg.com/global/en/on-campus/united-states-associate-job-opportunities',
                             'title': 'BCG US associate recruiting'}]}],
  'practice': [{'key': 'consulting',
                'reason': 'Develop quantitative and business reasoning skills using original exercises.'},
               {'key': 'consulting_cases',
                'reason': 'Work through linked cases and justify recommendations with evidence.'}],
  'preparation_steps': ['Review the associate recruiting programme and official preparation resources.',
                        'Practise chart reading and business arithmetic before timing your work.',
                        'Solve several linked cases and summarize your recommendation and supporting evidence.'],
  'verified_on': '2026-12-22',
  'is_published': True},
 {'slug': 'linklaters',
  'company': 'Linklaters',
  'industry': 'Legal services',
  'scope': 'Early careers, trainee and related programmes',
  'summary': 'Prepare for Linklaters’ early-career online assessment and legal interview process with critical '
             'reasoning and evidence-based practice.',
  'sections': [{'title': 'Online assessment',
                'detail': 'Linklaters describes a three-module assessment based on its success framework; time and '
                          'accuracy are recorded in its critical reasoning element.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.linklaters.com/en/careers/early-careers/your-application',
                             'title': 'Linklaters early careers application'}]},
               {'title': 'Later stages',
                'detail': 'The careers page explains that stages depend on the programme. The assessment centre '
                          'includes a written case exercise and interviews.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.linklaters.com/en/careers/early-careers/your-application',
                             'title': 'Linklaters early careers application'}]}],
  'practice': [{'key': 'watson_glaser',
                'reason': 'Practise drawing justified conclusions and distinguishing assumptions from evidence. This '
                          'develops critical thinking skills.'},
               {'key': 'verbal_reasoning',
                'reason': 'Practise deciding which conclusions can be supported by written passages.'}],
  'preparation_steps': ['Review the official preparation hub and check your deadline.',
                        'Practise critical reasoning slowly and explain why each rejected option is unsupported.',
                        'Try timed passage analysis and prepare examples of commercial interest and teamwork.'],
  'verified_on': '2026-12-22',
  'is_published': True},
 {'slug': 'amazon',
  'company': 'Amazon',
  'industry': 'Technology',
  'scope': 'Software development engineer recruitment',
  'summary': 'Explore Amazon’s software development engineer online assessment and technical interview preparation, '
             'with supplementary reasoning practice.',
  'sections': [{'title': 'Online coding assessment',
                'detail': 'Amazon identifies a coding exercise in its software development engineer assessment and '
                          'links to a sample challenge.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.amazon.jobs/content/en-gb/how-we-hire/interview-prep/software-development-topics',
                             'title': 'Amazon software development interview preparation'}]},
               {'title': 'Technical interview subjects',
                'detail': 'Amazon recommends reviewing computer science fundamentals and practising coding; exact '
                          'topics should be confirmed with the recruiting contact.',
                'evidence': 'employer',
                'sources': [{'url': 'https://www.amazon.jobs/content/en-gb/how-we-hire/interview-prep/software-development-topics',
                             'title': 'Amazon software development interview preparation'}]}],
  'practice': [{'key': 'aptitude',
                'reason': 'Use general logic drills as supplementary preparation alongside your coding practice.'}],
  'preparation_steps': ['Complete the official Amazon sample coding challenge.',
                        'Review data structures, algorithms and problem solving relevant to your role.',
                        'Practise explaining your approach and testing edge cases. MindMetric offers supplementary '
                        'reasoning practice.'],
  'verified_on': '2026-12-22',
  'is_published': True}]

def seed_guides(apps, schema_editor):
    Guide = apps.get_model("pages", "EmployerPreparationGuide")
    for data in GUIDES:
        values = {**data}
        slug = values.pop("slug")
        Guide.objects.get_or_create(slug=slug, defaults=values)


class Migration(migrations.Migration):
    dependencies = [("pages", "0021_employer_preparation_guide")]
    operations = [migrations.RunPython(seed_guides, migrations.RunPython.noop)]
