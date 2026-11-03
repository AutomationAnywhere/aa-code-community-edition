/*
 * Copyright (c) 2024 Automation Anywhere.
 * All rights reserved.
 *
 * This software is the proprietary information of Automation Anywhere.
 * You shall use it only in accordance with the terms of the license agreement
 * you entered into with Automation Anywhere.
 */
/**
 *
 */
package com.automationanywhere.botcommand.samples.commands.basic;

import com.automationanywhere.botcommand.data.Value;
import com.automationanywhere.botcommand.data.impl.StringValue;
import com.automationanywhere.botcommand.exception.BotCommandException;
import com.automationanywhere.commandsdk.annotations.*;
import com.automationanywhere.commandsdk.annotations.rules.NotEmpty;
import com.automationanywhere.commandsdk.i18n.Messages;
import com.automationanywhere.commandsdk.i18n.MessagesFactory;
import com.automationanywhere.commandsdk.model.AttributeType;
import com.automationanywhere.commandsdk.model.DataType;
import com.automationanywhere.core.security.SecureString;
import org.apache.commons.logging.Log;
import org.apache.logging.log4j.LogManager;
import org.apache.logging.log4j.Logger;

import java.util.List;

import static com.automationanywhere.commandsdk.model.AttributeType.*;
import static com.automationanywhere.commandsdk.model.DataType.STRING;

@BotCommand

//CommandPks adds required information to be dispalable on GUI.
@CommandPkg(
		//Unique name inside a package and label to display.
		name = "MultiSeletText", label = "[[multiselect.label]]",
		node_label = "[[multiselect.node.label]]", documentation_url = "xyz", description = "multi select description", icon = "pkg.svg",
		
		//Return type information. return_type ensures only the right kind of variable is provided on the UI. 
		return_label = "[[multiselect.return.label]]", return_type = STRING, return_required = true)
public class MultiSelect {
	private static Logger log = LogManager.getLogger(MultiSelect.class);
	//Messages read from full qualified property file name and provide i18n capability.
	private static final Messages MESSAGES = MessagesFactory
			.getMessages("com.automationanywhere.botcommand.samples.messages");

	//Identify the entry point for the action. Returns a Value<String> because the return type is String. 
	@Execute
	public Value<String> action(
			@Idx(index = "1", type = MULTISELECT,
					options = {
							@Idx.Option(index = "1.1", pkg = @Pkg( label = "Option 1 label", value = "Option1")),
							@Idx.Option(index = "1.2", pkg = @Pkg( label = "Option 2 label", value = "Option2")),
							@Idx.Option(index = "1.3", pkg = @Pkg( label = "Option 3 label", value = "Option3"))
					})
			//Pkg for the caseType itself.
			@Pkg(label = "[[Uppercase.caseType.label]]")
			List<Value> multiselect) {
		//Return StringValue.
		log.info("Multiselect value {}", multiselect.get(0));
		log.info("Multiselect value {}", multiselect.get(1));
		String result = new StringValue(multiselect.get(0)).get().concat(new StringValue(multiselect.get(1)).get());
		log.info("Result is : {}", result);
		return new StringValue(result);
	}
}
