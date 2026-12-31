export function BrandLogo({ dark = false }: { dark?: boolean }) {
  return (
    <div
      className={`inline-flex items-center shrink-0 ${
        dark ? 'bg-[#FBF6F0] rounded-lg px-2 py-1' : ''
      }`}
    >
      <img
        src="/scopepilot-logo.jpg"
        alt="ScopePilot"
        className={`w-auto object-contain select-none ${
          dark ? 'h-7' : 'h-8 sm:h-9 rounded-md'
        }`}
        draggable={false}
      />
    </div>
  );
}
