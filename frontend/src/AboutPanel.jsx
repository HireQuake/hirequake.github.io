import { changeLanguage, inLanguage, LANG, t } from "./i18n.js";

// Keep in step with the pipelines.
const TIERS = [
  ["high", t("Taken from the employer or the state: the company's own job board (Greenhouse, Ashby, Workday and others), the public job services of Sweden and Czechia, and the notices that employers in the US (WARN) and Quebec must file before a mass layoff.")],
  ["medium", t("Read by someone in between: large job cuts in the EU and Norway collected from the press by Eurofound, an EU agency, and jobs from company career pages or the Adzuna aggregator.")],
  ["low", t("News headlines (GDELT) matched by keyword. A hint, not a confirmed fact. Drawn faded.")],
];
const INTRO = [
  t("A live map of the tech labour market. Every green icon is a job that is open now, every red one a layoff of the past year. From afar, places are bubbles sized by their number of jobs; a red edge means there were layoffs too. Zoom in and each job gets an icon for its role. Recent ones are brighter. 3D turns the bubbles into columns."),
  t("The shadow on the map is the night, where it is now. Jobs that flash are new since your last visit or since you opened the page. The numbers at the top count what is on the screen, without the far side of the globe; the globe button switches to a flat map."),
  t("Search understands several words at once: “remote python germany”, “junior data berlin”. “List & RSS” next to the filters opens the same jobs as a page that any feed reader can follow. Ads older than six months are hidden until “Posted” in the filters says otherwise. Saved jobs, watched companies and the time of your last visit stay in this browser and are sent nowhere."),
];
const DETAILS = [
  t("Positions. Most sources name a city, not an address. Its jobs are spread around the city centre so that each can be seen: an icon is not an office. Hollow circles are jobs and layoffs known only to a country, state or district."),
  t("One job, several cities. A company often publishes a job once per city. Such ads are an icon in each city but one job in the lists and totals. They are matched by company, title and skills, so two openings that read the same count as one."),
  t("Skills, roles, salaries, workplace. Skills are found in the text of the ad, which can name some that the job does not require; Workday boards give only the title. The role and level are guessed from the job title and can be wrong. Salary and workplace are shown only when the employer published them."),
  t("What is missing. This is not every job in the world: it covers companies whose job board can be read, and the public job services only of Sweden and Czechia. An ad that lists several cities itself is shown in the first. “Remote” without a country is left out. Layoffs cover the EU, Norway, Quebec and a few US states, so an empty country means no data, not no layoffs."),
  t("When a job disappears. It leaves the map once the company takes it down. If a company’s board does not answer, its jobs stay as they were rather than count as closed. Replay shows today’s open jobs by posting date; jobs closed since are not in it."),
];
const SOURCES = t("Sources: Arbetsförmedlingen/JobTech (CC0), the Czech Labour Office (MPSV), Eurofound ERM, US state WARN lists, CanaryWhistle (US WARN notices, CC BY 4.0), the ministry of labour of Quebec, jobs.ge, jobsearch.az, company job boards. Place names: GeoNames, CC BY 4.0.");

/** The words up to the first full stop are the heading. */
function Detail({ text }) {
  const end = text.indexOf(".") + 1;
  return <p className="about-text"><b>{text.slice(0, end)}</b>{text.slice(end)}</p>;
}

/** What the map shows and what it does not know. */
export default function AboutPanel({ onClose }) {
  return (
    <div className="about-backdrop" onClick={onClose}>
      <div className="panel about-panel" role="dialog" aria-label={t("About Hire Quake")} onClick={(e) => e.stopPropagation()}>
        <div className="card-top">
          <span className="panel-title">{t("About Hire Quake")}</span>
          <span>
            <button className="link-btn" onClick={changeLanguage}>{t("По-русски")}</button>
            <button className="close-btn" onClick={onClose} aria-label={t("Close")}>×</button>
          </span>
        </div>
        {INTRO.map((text) => <p key={text} className="about-text">{text}</p>)}
        {TIERS.map(([tier, text]) => (
          <div key={tier} className="about-tier"><span className={`conf-pill conf-${tier}`}>{t(tier)}</span> {text}</div>
        ))}
        {DETAILS.map((text) => <Detail key={text} text={text} />)}
        <p className="about-text">{SOURCES}</p>
        <p className="about-text">
          <a href={`${inLanguage()}jobs/`}>{t("Jobs by skill and place")}</a> · <a href={`${inLanguage()}market/`}>{t("The market in numbers")}</a> · <a href={`${inLanguage()}layoffs/`}>{t("Layoffs")}</a> ·{" "}
          <a href={`${inLanguage()}company/`}>{t("Companies")}</a>
        </p>
      </div>
    </div>
  );
}
