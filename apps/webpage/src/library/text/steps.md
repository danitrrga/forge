1. Add Apex to this computer:

   ```sh
   plasma plugin add danitrrga/apex
   ```

   ```text
   plugins/apex -> ~/.plasma/data/plugins/apex/ebfeae98f30b (danitrrga/apex at ebfeae9)
   ```

2. Give it to a project that Plasma does not know yet:

   ```sh
   plasma project add ~/code/shop --plugin apex --apply
   ```

3. Open a new session in the project and type:

   ```text
   /apex:discuss a customer can keep a delivery address
   ```
