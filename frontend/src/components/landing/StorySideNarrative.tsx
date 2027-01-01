import { AnimatePresence, motion } from 'framer-motion';

export type StorySceneId = 1 | 2 | 3 | 4 | 5 | 6;

interface StorySideNarrativeProps {
  scene: StorySceneId;
  /** Progressive reveal step inside Scene 2 (questions) and Scene 4 (stages): 1..3 */
  step: 1 | 2 | 3;
}

const SCENE_2_QUESTIONS = [
  'What exactly needs to be built?',
  'Which requirements are confirmed?',
  'What is still undecided?',
] as const;

const SCENE_4_STAGES = [
  {
    num: '01',
    title: 'Extract requirements',
    body: 'Identify what the client actually requested.',
  },
  {
    num: '02',
    title: 'Verify the evidence',
    body: 'Connect requirements to the original client statements.',
  },
  {
    num: '03',
    title: 'Resolve dependencies',
    body: 'Separate work that is ready from work awaiting decisions.',
  },
] as const;

const SCENE_META: Record<StorySceneId, { label: string; heading: string; body?: string }> = {
  1: {
    label: '01 · The problem',
    heading: 'Every project starts with a conversation.',
    body: "But a conversation doesn't always become a clear project brief.",
  },
  2: {
    label: '02 · The confusion',
    heading: 'Important details often remain unclear.',
  },
  3: {
    label: '03 · Introducing ScopePilot',
    heading: 'Meet ScopePilot.',
    body: 'Turn unstructured client requests into clear, evidence-backed project requirements.',
  },
  4: {
    label: '04 · How ScopePilot works',
    heading: 'From ambiguity to actionable decisions.',
  },
  5: {
    label: '05 · Client alignment',
    heading: 'Get everyone on the same page.',
    body: 'Clients and freelancers align on the exact scope before work moves forward.',
  },
  6: {
    label: '06 · ScopePilot',
    heading: 'ScopePilot',
    body: 'Turn unclear requests into clear project scope.',
  },
};

export function StorySideNarrative({ scene, step }: StorySideNarrativeProps) {
  const meta = SCENE_META[scene];

  return (
    <>
      {/* Desktop: dedicated left-side editorial rail — never overlaps centered characters */}
      <aside
        aria-live="polite"
        aria-label="Story narration"
        className="hidden lg:flex flex-col absolute left-6 xl:left-10 top-1/2 -translate-y-1/2 z-20 w-[268px] xl:w-[300px] pointer-events-none"
      >
        <div className="relative pl-5 pr-4 py-5 rounded-2xl bg-[#FCFAF7]/88 backdrop-blur-md border border-[#E6DDD4]/90 shadow-[0_12px_32px_rgba(41,35,38,0.08)]">
          {/* Oxblood editorial hairline accent */}
          <span
            aria-hidden="true"
            className="absolute left-0 top-5 bottom-5 w-[3px] rounded-full bg-gradient-to-b from-[#642B38] via-[#873F4C] to-[#D9BFA5]"
          />

          {/* Compact 6-scene progress indicator */}
          <div className="flex items-center justify-between gap-2 mb-3">
            <span className="font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-[#642B38]">
              {meta.label}
            </span>
            <div className="flex items-center gap-1" aria-hidden="true">
              {([1, 2, 3, 4, 5, 6] as const).map((n) => (
                <span
                  key={n}
                  className={`h-1 rounded-full transition-all duration-300 ${
                    n === scene
                      ? 'w-4 bg-[#642B38]'
                      : n < scene
                        ? 'w-1.5 bg-[#D9BFA5]'
                        : 'w-1.5 bg-[#E6DDD4]'
                  }`}
                />
              ))}
            </div>
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={scene}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
              className="flex flex-col gap-2.5"
            >
              <h2
                className="text-[19px] xl:text-[21px] font-bold text-[#292326] leading-[1.2] tracking-[-0.02em]"
                style={{ fontFamily: '"Plus Jakarta Sans", Inter, sans-serif' }}
              >
                {meta.heading}
              </h2>

              {meta.body && (
                <p className="text-[13px] xl:text-[13.5px] text-[#40383A] leading-relaxed">
                  {meta.body}
                </p>
              )}

              {/* Scene 2: progressive clarifying questions */}
              {scene === 2 && (
                <ul className="mt-1 flex flex-col gap-2">
                  {SCENE_2_QUESTIONS.map((q, idx) => {
                    const visible = idx < step;
                    return (
                      <motion.li
                        key={q}
                        initial={false}
                        animate={{
                          opacity: visible ? 1 : 0.22,
                          x: visible ? 0 : -6,
                        }}
                        transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
                        className="flex items-start gap-2 text-[12.5px] leading-snug text-[#40383A]"
                      >
                        <span
                          aria-hidden="true"
                          className={`mt-1.5 h-1.5 w-1.5 rounded-full shrink-0 transition-colors ${
                            visible ? 'bg-[#642B38]' : 'bg-[#D9BFA5]'
                          }`}
                        />
                        <span className={visible ? 'font-medium text-[#292326]' : 'text-[#847879]'}>
                          {q}
                        </span>
                      </motion.li>
                    );
                  })}
                </ul>
              )}

              {/* Scene 4: progressive 3-stage workflow */}
              {scene === 4 && (
                <ol className="mt-1 flex flex-col gap-2.5">
                  {SCENE_4_STAGES.map((stage, idx) => {
                    const visible = idx < step;
                    const active = idx === step - 1;
                    return (
                      <motion.li
                        key={stage.num}
                        initial={false}
                        animate={{
                          opacity: visible ? 1 : 0.24,
                          y: visible ? 0 : 6,
                        }}
                        transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
                        className={`rounded-xl px-2.5 py-2 border transition-colors ${
                          active
                            ? 'bg-[#F6F0E8]/90 border-[#D9BFA5]'
                            : 'bg-transparent border-transparent'
                        }`}
                      >
                        <div className="flex items-baseline gap-1.5">
                          <span className="font-mono text-[10px] font-bold text-[#642B38]">
                            {stage.num}
                          </span>
                          <span className="text-[12.5px] font-semibold text-[#292326]">
                            {stage.title}
                          </span>
                        </div>
                        <p className="mt-0.5 text-[11.5px] leading-snug text-[#5A4F51]">
                          {stage.body}
                        </p>
                      </motion.li>
                    );
                  })}
                </ol>
              )}
            </motion.div>
          </AnimatePresence>
        </div>
      </aside>

      {/* Mobile / Tablet: compact top editorial caption safely below floating header */}
      <div
        aria-live="polite"
        className="lg:hidden absolute top-[68px] inset-x-3 sm:inset-x-6 z-20 flex justify-center pointer-events-none"
      >
        <div className="w-full max-w-md px-3.5 py-2.5 rounded-xl bg-[#FCFAF7]/90 backdrop-blur-md border border-[#E6DDD4]/90 shadow-sm">
          <div className="flex items-center justify-between gap-2 mb-1">
            <span className="font-mono text-[9.5px] font-semibold uppercase tracking-[0.12em] text-[#642B38]">
              {meta.label}
            </span>
            <div className="flex items-center gap-1" aria-hidden="true">
              {([1, 2, 3, 4, 5, 6] as const).map((n) => (
                <span
                  key={n}
                  className={`h-1 rounded-full transition-all duration-300 ${
                    n === scene ? 'w-3.5 bg-[#642B38]' : n < scene ? 'w-1 bg-[#D9BFA5]' : 'w-1 bg-[#E6DDD4]'
                  }`}
                />
              ))}
            </div>
          </div>

          <AnimatePresence mode="wait">
            <motion.div
              key={`${scene}-${scene === 2 || scene === 4 ? step : 0}`}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
            >
              <h2
                className="text-[14px] sm:text-[15px] font-bold text-[#292326] leading-tight"
                style={{ fontFamily: '"Plus Jakarta Sans", Inter, sans-serif' }}
              >
                {meta.heading}
              </h2>
              {meta.body && (
                <p className="mt-0.5 text-[11.5px] sm:text-[12px] text-[#40383A] leading-snug">
                  {meta.body}
                </p>
              )}
              {scene === 2 && (
                <p className="mt-0.5 text-[11.5px] font-medium text-[#642B38]">
                  {SCENE_2_QUESTIONS[step - 1]}
                </p>
              )}
              {scene === 4 && (
                <p className="mt-0.5 text-[11.5px] text-[#40383A] leading-snug">
                  <span className="font-mono font-bold text-[#642B38]">
                    {SCENE_4_STAGES[step - 1].num}
                  </span>{' '}
                  <span className="font-semibold text-[#292326]">
                    {SCENE_4_STAGES[step - 1].title}
                  </span>
                  {' — '}
                  {SCENE_4_STAGES[step - 1].body}
                </p>
              )}
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </>
  );
}
