# Text entry in Recorder: evidence

Same flow on each site, run on a real Mac TaskBot (Recorder SETTEXT vs. Recorder CLICK + Keystrokes). Success = the **app's own response**
appeared (next page / result text), not that the field showed the text. Public practice sites, published demo logins, no real data.

| Site | Page type (served HTML) | SETTEXT | Click + Keystrokes | Response checked |
|---|---|---|---|---|
| the-internet.herokuapp.com/login | server-rendered, inputs in markup | pass | pass | "You logged into a secure area!" |
| practicetestautomation.com (login) | server-rendered, inputs in markup | pass | pass | "Logged In Successfully" |
| saucedemo.com | React, empty `#root` shell | **fail** ("Username is required") | pass | "Thank you for your order!" |
| opensource-demo.orangehrmlive.com | Vue, empty `#app` shell | **fail** (never reached Dashboard) | pass | "Dashboard" |
| demoqa.com/text-box | React, empty `#root` shell | pass | pass | "Name:Test Shopper" |

Takeaways: framework alone does not decide it (DemoQA is React and accepts SETTEXT). Reading the field back does not prove anything
(SauceDemo showed the text and still rejected it). Click + Keystrokes worked on every site, at the cost of needing the window in front.
